#!/usr/bin/env python
# -*- coding: utf-8 -*-

"""
iSymPred Record Predictor - Probabilistic Version
=================================================

基于宿主系统发育关系的概率推断预测器

核心算法:
1. Host Phylogenetic Decay: P_host = e^(-α × D_LCA)
2. Evidence & Abundance Activation: P_base = P_evidence × sigmoid(CLR)
3. Noisy-OR Integration: P(Function) = 1 - ∏(1 - P_imputed_i)

优势:
- 纯概率框架，数学意义明确
- 基于真实系统发育距离（非字符串匹配）
- Noisy-OR 整合多条证据
- 结果可解释性强
"""

import pandas as pd
import numpy as np
import re
import argparse
import sys
import os
import math
from pathlib import Path
from collections import defaultdict
from typing import Dict, List, Tuple, Optional, Any

# 使用 ete3 进行分类查询（替代本地 SQLite 数据库）
try:
    from ete3 import NCBITaxa
    NCBI_TAXA_AVAILABLE = True
except ImportError:
    NCBI_TAXA_AVAILABLE = False
    print("[Warning] ete3 not installed. Host taxonomy query will be disabled.")
    print("[Info] Install with: pip install ete3")


class RecordPredictorProbabilistic:
    """
    基于概率推断的共生菌功能预测器

    核心特点:
    - 使用 NCBI Taxonomy 计算真实的系统发育距离
    - 基于指数衰减的宿主亲缘关系传递概率
    - 使用 Noisy-OR 整合多重证据
    """

    # 用于清理分类名后缀的正则表达式模式
    TAXONOMY_SUFFIX_PATTERN = re.compile(r'_[A-Z]_\d+$|_\d+$')

    # === 概率推断参数 ===
    # 宿主转移概率衰减系数 (α)
    # α = 0.5 意味着:
    #   D=0 (同种): P=1.0
    #   D=1 (同属): P=0.61
    #   D=2 (同科): P=0.37
    #   D=3 (同目): P=0.22
    #   D=6 (跨门): P=0.02
    HOST_DECAY_ALPHA = 0.5

    # 证据等级 → 证据可信度映射
    # 线性映射: evidence_level (1-5) → P_evidence (0.5-1.0)
    EVIDENCE_TO_PROB = {
        1: 0.50,  # 低证据
        2: 0.65,  # 基础证据
        3: 0.80,  # 中等证据
        4: 0.90,  # 高证据
        5: 1.00,  # 最高证据
    }

    # CLR Sigmoid 参数
    # k: 曲线陡峭程度
    # theta: 曲线中点（阈值）
    CLR_K = 0.5
    CLR_THETA = 2.0  # CLR=2 时 sigmoid ≈ 0.73

    # 通用记录（General）的默认传递概率
    GENERAL_HOST_PROB = 0.30

    def __init__(self, db_path, host_db_path=None, user_host=None, leaf_only=False):
        """
        初始化概率推断预测器

        Args:
            db_path: 共生菌数据库路径 (record_db.tsv)
            host_db_path: [已废弃] 保留参数以保持向后兼容
            user_host: 用户提供的宿主拉丁名
            leaf_only: 是否仅输出叶子功能（默认 False）
        """
        self.db = self._load_database(db_path)
        self.user_host = user_host
        self.host_taxonomy = None
        self.leaf_only = leaf_only

        # === CLR 转换相关参数 ===
        self.clr_values = None
        self.geometric_mean = None

        # === 加载功能层级关系 ===
        db_dir = Path(db_path).parent
        function_tag_path = db_dir / 'function_tag.tsv'
        self.func_hierarchy = self._load_function_hierarchy(function_tag_path)

        # === 初始化 NCBI Taxonomy 查询工具 ===
        self.ncbi = None
        if NCBI_TAXA_AVAILABLE:
            try:
                self.ncbi = NCBITaxa()
                print("[Info] Using ete3 NCBITaxa for host taxonomy queries")
            except Exception as e:
                print(f"[Warning] Failed to initialize NCBITaxa: {e}")
                self.ncbi = None

        # 如果提供了宿主信息，查询宿主分类
        if user_host:
            self.host_taxonomy = self._query_host_taxonomy_ete3(user_host)

    def _clean_taxonomy_name(self, name):
        """
        清理分类名，移除细致分类后缀（模糊匹配）

        Args:
            name: 原始分类名

        Returns:
            str: 清理后的分类名
        """
        if not name or pd.isna(name):
            return ''

        name = str(name).strip()
        # 移除后缀
        cleaned = self.TAXONOMY_SUFFIX_PATTERN.sub('', name)
        return cleaned.strip()

    def _load_function_hierarchy(self, function_tag_path):
        """加载功能层级关系"""
        parent_map = {}
        category_map = {}
        children_map = defaultdict(list)

        try:
            if function_tag_path.exists():
                df = pd.read_csv(function_tag_path, sep='\t')
                for _, row in df.iterrows():
                    func = str(row.get('function', '')).strip()
                    parent = str(row.get('parent', '')).strip()
                    category = str(row.get('category', '')).strip()

                    if func:
                        if parent and parent != 'None' and parent != func:
                            parent_map[func] = parent
                            children_map[parent].append(func)
                        else:
                            parent_map[func] = None

                        if category and category != 'None':
                            category_map[func] = category
        except Exception as e:
            print(f"[Warning] Failed to load function hierarchy: {e}")

        return {
            'parent_map': parent_map,
            'category_map': category_map,
            'children_map': children_map
        }

    def _query_host_taxonomy_ete3(self, latin_name):
        """
        使用 ete3 查询宿主的分类信息

        Returns:
            dict: {'order', 'family', 'genus', 'species', 'taxid', 'lineage'}
        """
        if not self.ncbi:
            return None

        try:
            name2taxid = self.ncbi.get_name_translator([latin_name])
            if not name2taxid or latin_name not in name2taxid:
                print(f"[Warning] Host '{latin_name}' not found in NCBI Taxonomy")
                return None

            taxid = name2taxid[latin_name][0]
            lineage = self.ncbi.get_lineage(taxid)
            ranks = self.ncbi.get_rank(lineage)
            names = self.ncbi.get_taxid_translator(lineage)

            targets = {
                "order": "N/A",
                "family": "N/A",
                "genus": "N/A",
                "species": latin_name,
                "taxid": taxid,
                "lineage": lineage
            }

            for tid in lineage:
                rank = ranks.get(tid, "")
                name = names.get(tid, "")
                if rank == "order":
                    targets["order"] = name
                elif rank == "family":
                    targets["family"] = name
                elif rank == "genus":
                    targets["genus"] = name

            print(f"[Host Taxonomy] {latin_name} -> Order: {targets['order']}, Family: {targets['family']}, Genus: {targets['genus']}")
            return targets

        except Exception as e:
            print(f"[Error] Failed to query host taxonomy via ete3: {e}")
            return None

    def _calculate_phylogenetic_distance(self, db_host):
        """
        计算用户宿主与数据库宿主之间的系统发育距离（基于 LCA）

        Args:
            db_host: 数据库中的宿主物种名

        Returns:
            int: 分类学距离 (0-6, 999表示无法计算)
        """
        if not self.user_host or not self.host_taxonomy or not self.ncbi:
            return 999

        db_host = str(db_host).strip()
        if db_host.lower() in ['general', 'n/a', '*', '']:
            return 999

        try:
            name2taxid = self.ncbi.get_name_translator([db_host])
            if not name2taxid or db_host not in name2taxid:
                return 999

            db_taxid = name2taxid[db_host][0]
            user_taxid = self.host_taxonomy.get('taxid')

            if not user_taxid:
                return 999

            if db_taxid == user_taxid:
                return 0

            user_lineage = self.host_taxonomy.get('lineage', [])
            db_lineage = self.ncbi.get_lineage(db_taxid)

            common_ancestors = set(user_lineage) & set(db_lineage)
            if not common_ancestors:
                return 6

            ranks = self.ncbi.get_rank(list(common_ancestors))

            standard_ranks = ["species", "genus", "family", "order", "class", "phylum", "superkingdom"]
            rank_distance = {
                "species": 0, "genus": 1, "family": 2, "order": 3,
                "class": 4, "phylum": 5, "superkingdom": 6
            }

            for rank in standard_ranks:
                for taxid, tid_rank in ranks.items():
                    if tid_rank == rank:
                        return rank_distance.get(rank, 6)

            return 6

        except Exception:
            return 999

    def _calculate_host_transfer_probability(self, db_host):
        """
        模块一：计算宿主转移概率 P_host = e^(-α × D_LCA)

        基于系统发育距离的指数衰减模型

        Args:
            db_host: 数据库宿主名

        Returns:
            float: 0-1 之间的转移概率
        """
        distance = self._calculate_phylogenetic_distance(db_host)

        # 无法计算距离时使用默认概率
        if distance >= 999:
            return self.GENERAL_HOST_PROB

        # 指数衰减: P = e^(-α × D)
        probability = math.exp(-self.HOST_DECAY_ALPHA * distance)
        return probability

    def _calculate_evidence_probability(self, evidence_level):
        """
        模块二（部分）：将证据等级映射为证据可信度

        Args:
            evidence_level: 证据等级 (1-5)

        Returns:
            float: 0.5-1.0 的证据可信度
        """
        return self.EVIDENCE_TO_PROB.get(evidence_level, 0.65)

    def _calculate_abundance_activation(self, clr_value):
        """
        模块二（部分）：使用 Sigmoid 函数将 CLR 值映射为丰度激活度

        公式: sigmoid(k × (CLR - theta))
        当 CLR >> theta 时，激活度接近 1
        当 CLR << theta 时，激活度接近 0

        Args:
            clr_value: CLR 转换后的丰度值

        Returns:
            float: 0-1 的激活度
        """
        sigmoid_value = 1 / (1 + math.exp(-self.CLR_K * (clr_value - self.CLR_THETA)))
        return sigmoid_value

    def _calculate_imputed_probability(self, clr_value, evidence_level, db_host):
        """
        模块二：计算单条记录的 imputed probability

        P_imputed = P_host × P_evidence × P_abundance

        或按专家建议简化版本:
        P_imputed = P_evidence × sigmoid(CLR)

        Args:
            clr_value: CLR 丰度值
            evidence_level: 证据等级 (1-5)
            db_host: 数据库宿主名

        Returns:
            float: 0-1 的 imputed probability
        """
        # 获取各组件概率
        p_host = self._calculate_host_transfer_probability(db_host)
        p_evidence = self._calculate_evidence_probability(evidence_level)
        p_abundance = self._calculate_abundance_activation(clr_value)

        # 综合计算（乘法确保各条件都满足）
        # P_imputed = P_host × P_evidence × P_abundance
        p_imputed = p_host * p_evidence * p_abundance

        # 限制最大值为 0.99，避免概率爆炸
        return min(p_imputed, 0.99)

    def _noisy_or_integration(self, probabilities):
        """
        模块三：Noisy-OR 整合多条证据

        公式: P(Function) = 1 - ∏(1 - P_i)

        意义:
        - 单一强证据 → 高概率
        - 多条弱证据累积 → 推高概率
        - 完全无证据 → P = 0

        Args:
            probabilities: list of P_imputed values

        Returns:
            float: 整合后的功能概率
        """
        if not probabilities:
            return 0.0

        # Noisy-OR: P = 1 - Π(1 - P_i)
        combined = 1.0
        for p in probabilities:
            combined *= (1 - p)

        return 1.0 - combined

    def _clr_transformation(self, abundance_series):
        """
        计算中心对数比转换 (CLR)

        CLR(x_i) = ln(x_i) - mean(ln(x))

        Args:
            abundance_series: 丰度值序列

        Returns:
            pd.Series: CLR 转换后的值
        """
        # 移除零值（加 1 避免 log(0)）
        abundances = abundance_series + 1

        # 计算几何均值
        log_abundances = np.log(abundances)
        geometric_mean = np.exp(log_abundances.mean())

        # CLR 转换
        clr_values = np.log(abundances / geometric_mean)

        return pd.Series(clr_values, index=abundance_series.index)

    def _load_database(self, db_path):
        """加载数据库"""
        print(f"Loading database from {db_path}...")
        try:
            df = pd.read_csv(db_path, sep='\t')
        except Exception as e:
            print(f"[Error] Failed to load DB: {e}")
            sys.exit(1)

        species_map = {}
        genus_map = {}

        # 确保必要字段存在
        if 'host' not in df.columns: df['host'] = 'General'
        if 'description' not in df.columns: df['description'] = ''
        if 'evidence' not in df.columns: df['evidence'] = ''
        if 'host_order' not in df.columns: df['host_order'] = '*'
        if 'host_family' not in df.columns: df['host_family'] = '*'
        if 'evidence_level' not in df.columns: df['evidence_level'] = 2

        for _, row in df.iterrows():
            raw_tax = str(row.get('taxonomy', ''))
            g_match = re.search(r'g__([^;]+)', raw_tax)
            s_match = re.search(r's__([^;]+)', raw_tax)

            genus_raw = g_match.group(1).strip() if g_match else None
            species_raw = s_match.group(1).strip() if s_match else None

            genus = self._clean_taxonomy_name(genus_raw) if genus_raw else None
            species = self._clean_taxonomy_name(species_raw) if species_raw else None

            if not genus or genus == '*': continue

            if genus not in genus_map: genus_map[genus] = []
            genus_map[genus].append(row)

            if species and species != '*' and 'unclassified' not in species.lower():
                full_name = species if genus in species else f"{genus} {species}"
                if full_name not in species_map: species_map[full_name] = []
                species_map[full_name].append(row)

        print(f"Database loaded: {len(species_map)} species keys, {len(genus_map)} genus keys.")
        print(f"[Probabilistic] Using phylogenetic decay: P_host = e^(-{self.HOST_DECAY_ALPHA} × D_LCA)")
        return {'species': species_map, 'genus': genus_map}

    def _parse_input_taxon(self, taxon_str):
        """
        解析输入分类字符串

        Args:
            taxon_str: 如 "g__Genus;s__Species"

        Returns:
            tuple: (genus, species)
        """
        if not taxon_str or pd.isna(taxon_str):
            return '', ''

        taxon_str = str(taxon_str).strip()

        g_match = re.search(r'g__([^;]+)', taxon_str)
        s_match = re.search(r's__([^;]+)', taxon_str)

        genus = self._clean_taxonomy_name(g_match.group(1)) if g_match else ''
        species_raw = self._clean_taxonomy_name(s_match.group(1)) if s_match else ''

        # 处理 species 缺失或 unclassified
        if not species_raw or 'unclassified' in species_raw.lower() or species_raw == '*':
            species = ''
        else:
            species = species_raw

        return genus, species

    def predict(self, input_file, output_prefix=None, output_feature_matrix=False, exclude_dois=None):
        """
        执行功能预测

        Args:
            input_file: 标准化输入文件路径 (Taxon | Abundance)
            output_prefix: 输出文件前缀
            output_feature_matrix: 是否输出特征矩阵（用于 ML 训练）
            exclude_dois: Set of DOI strings to exclude from database queries.
                        用于留一文献验证，避免标签泄露

        Returns:
            dict: 包含 func_results, predictions, feature_matrix
        """
        # 读取输入
        df = pd.read_csv(input_file, sep='\t')
        if df.empty:
            print("[Error] Empty input file")
            return None

        df.columns = ['Taxon', 'Abundance']

        # 计算 CLR 转换
        self.clr_values = self._clr_transformation(df['Abundance'])

        # 计算 Shannon Index（样本级别多样性）
        shannon_idx = self._calculate_shannon_index(df['Abundance'])

        # 构建 {genus: clr_value} 映射（用于属级别匹配）
        genus_clr = {}
        for idx, row in df.iterrows():
            genus, species = self._parse_input_taxon(row['Taxon'])
            if genus:
                genus_clr[genus] = max(genus_clr.get(genus, 0), self.clr_values.get(idx, 0))

        # 存储每个 (Taxon, Function) 的所有 P_imputed 值（用于 Noisy-OR）
        # 结构: {(taxon, function): [p_imputed_1, p_imputed_2, ...]}
        imputed_probabilities = defaultdict(list)
        taxon_function_details = defaultdict(list)

        total_reads = df['Abundance'].sum()
        if total_reads == 0:
            print("[Warning] Total reads is 0")
            return None

        # === 遍历每个 Taxon ===
        for idx, row in df.iterrows():
            taxon = row['Taxon']
            abundance = row['Abundance']
            genus, species = self._parse_input_taxon(taxon)

            if not genus:
                continue

            # 查找匹配记录
            matched_records = []
            match_type = None

            # 种级别匹配
            if species:
                full_name = f"{genus} {species}" if genus not in species else species
                if full_name in self.db['species']:
                    matched_records = self.db['species'][full_name]
                    match_type = "Species"

            # 属级别匹配
            if not matched_records and genus in self.db['genus']:
                matched_records = self.db['genus'][genus]
                match_type = "Genus"

            if not matched_records:
                continue

            # 获取当前 Taxon 的 CLR 值
            clr_value = self.clr_values.get(idx, 0.0)

            # === 遍历匹配记录，计算 P_imputed ===
            for rec in matched_records:
                func_name = rec['function']
                if func_name.lower() == 'other':
                    continue

                # === [Leave-One-DOI-Out] 排除指定 DOI 的记录 ===
                if exclude_dois:
                    rec_doi = str(rec.get('evidence', '')).strip()
                    if rec_doi in exclude_dois:
                        continue  # 跳过来自被排除 DOI 的记录

                db_host = str(rec.get('host', 'General'))
                evidence_level = int(rec.get('evidence_level', 2))

                # 计算单条记录的 imputed probability
                p_imputed = self._calculate_imputed_probability(
                    clr_value=clr_value,
                    evidence_level=evidence_level,
                    db_host=db_host
                )

                # 存储（用于 Noisy-OR 整合）
                key = (taxon, func_name)
                imputed_probabilities[key].append(p_imputed)

                # 存储详细信息
                p_host = self._calculate_host_transfer_probability(db_host)
                p_evidence = self._calculate_evidence_probability(evidence_level)
                p_abundance = self._calculate_abundance_activation(clr_value)

                taxon_function_details[key].append({
                    'p_imputed': p_imputed,
                    'p_host': p_host,
                    'p_evidence': p_evidence,
                    'p_abundance': p_abundance,
                    'clr_value': clr_value,
                    'evidence_level': evidence_level,
                    'db_host': db_host,
                    'match_type': match_type,
                    'doi': str(rec.get('evidence', ''))
                })

        # === Noisy-OR 整合 ===
        func_results = {}
        for (taxon, func_name), probs in imputed_probabilities.items():
            p_combined = self._noisy_or_integration(probs)
            func_results[func_name] = {
                'probability': p_combined,
                'contributors': taxon_function_details[(taxon, func_name)],
                'taxon': taxon,
                'num_evidence_records': len(probs)
            }

        # === 概率层级传播 ===
        self._propagate_probability_to_parents(func_results)

        # === 排序并输出 ===
        sorted_funcs = sorted(
            func_results.items(),
            key=lambda x: x[1]['probability'],
            reverse=True
        )

        # 准备输出
        output_rows = []
        for func_name, data in sorted_funcs:
            contributors = data['contributors']
            top_contributor = max(contributors, key=lambda x: x['p_imputed']) if contributors else {}

            output_rows.append({
                'Function': func_name,
                'Probability': round(data['probability'], 4),
                'Contributor_Count': data['num_evidence_records'],
                'Top_Contributor': top_contributor.get('taxon', ''),
                'Top_P_Imputed': round(top_contributor.get('p_imputed', 0), 4),
                'Top_P_Host': round(top_contributor.get('p_host', 0), 2),
                'Top_P_Evidence': round(top_contributor.get('p_evidence', 0), 2),
                'Top_P_Abundance': round(top_contributor.get('p_abundance', 0), 2),
                'Top_CLR': round(top_contributor.get('clr_value', 0), 4),
                'Top_Evidence_Level': top_contributor.get('evidence_level', 0),
                'Category': self.func_hierarchy['category_map'].get(func_name, 'Unknown')
            })

        result_df = pd.DataFrame(output_rows)

        # === 生成特征矩阵（用于 ML 训练）===
        feature_matrix = None
        if output_feature_matrix:
            feature_matrix = self._generate_feature_matrix(
                taxon_function_details, func_results, shannon_idx
            )

            if output_prefix and feature_matrix is not None:
                feature_path = f"{output_prefix}_feature_matrix.tsv"
                feature_matrix.to_csv(feature_path, sep='\t', index=False)
                print(f"[Output] Feature matrix saved to: {feature_path}")

        # 保存预测结果
        if output_prefix:
            output_path = f"{output_prefix}_predictions.tsv"
            result_df.to_csv(output_path, sep='\t', index=False)
            print(f"[Output] Predictions saved to: {output_path}")

        return {
            'func_results': func_results,
            'predictions': result_df,
            'feature_matrix': feature_matrix
        }

    def _calculate_shannon_index(self, abundance_series):
        """
        计算 Shannon 多样性指数

        H = -Σ p_i * ln(p_i)

        Args:
            abundance_series: 丰度值序列

        Returns:
            float: Shannon index
        """
        # 过滤零值
        abundances = abundance_series[abundance_series > 0]
        if len(abundances) == 0:
            return 0.0

        # 计算比例
        total = abundances.sum()
        proportions = abundances / total

        # 计算 Shannon index
        shannon = -np.sum(proportions * np.log(proportions))
        return shannon

    def _generate_feature_matrix(self, taxon_function_details, func_results, shannon_idx):
        """
        生成特征矩阵（与旧版 RecordPredictor 格式兼容）

        生成与旧版相同的 8 维特征：
        1. CLR_Abundance
        2. Match_Level_Score
        3. Host_Match_Weight_Max
        4. Evidence_Level_Max
        5. Adjusted_Score_Max (= Combined_Probability from Noisy-OR)
        6. DB_Literature_Count
        7. Shannon_Index
        8. Rank_By_Abundance

        Args:
            taxon_function_details: {(taxon, func): [details...]}
            func_results: {func_name: {probability, contributors, ...}}
            shannon_idx: Shannon diversity index

        Returns:
            pd.DataFrame: 特征矩阵
        """
        feature_rows = []

        # 获取按丰度排序的 taxon 列表（用于 Rank_By_Abundance）
        all_taxons = list(set(k[0] for k in taxon_function_details.keys()))
        # 简化：使用 CLR 值作为丰度代理
        taxon_clr_map = {}
        for (taxon, func), details in taxon_function_details.items():
            clr_vals = [d['clr_value'] for d in details]
            taxon_clr_map[taxon] = max(clr_vals) if clr_vals else 0

        sorted_taxons = sorted(all_taxons, key=lambda t: taxon_clr_map.get(t, 0), reverse=True)
        taxon_rank = {t: i + 1 for i, t in enumerate(sorted_taxons)}

        # 按 (Taxon, Function) 分组
        grouped = defaultdict(list)
        for (taxon, func), details in taxon_function_details.items():
            grouped[(taxon, func)].extend(details)

        for (taxon, function), details_list in grouped.items():
            # === Feature 1: CLR_Abundance ===
            clr_abundance = max(d['clr_value'] for d in details_list)

            # === Feature 2: Match_Level_Score ===
            # 如果有任意一条是 Species 匹配，则为 1.0，否则为 0.6
            match_type = details_list[0]['match_type']
            match_level_score = 1.0 if match_type == "Species" else 0.6

            # === Feature 3: Host_Match_Weight_Max ===
            # 使用 P_host 作为宿主匹配权重（替代旧版的 0.8-1.5）
            p_host_max = max(d['p_host'] for d in details_list)
            # 将概率转换为权重（0.5-1.5 范围）
            host_weight_max = 0.5 + p_host_max  # 0.5-1.5

            # === Feature 4: Evidence_Level_Max ===
            evidence_lvl_max = max(d['evidence_level'] for d in details_list)

            # === Feature 5: Adjusted_Score_Max ===
            # 使用 Noisy-OR 整合后的概率
            if function in func_results:
                adj_score_max = func_results[function]['probability']
            else:
                adj_score_max = max(d['p_imputed'] for d in details_list)

            # === Feature 6: DB_Literature_Count ===
            # 基于 DOI 去重
            dois = set()
            for d in details_list:
                doi = d.get('doi', '')
                if doi and doi.lower() not in ['', 'nan', 'none', 'n/a', '-']:
                    dois.add(doi)
            db_literature_count = len(dois) if dois else 1

            # === Feature 7: Shannon_Index ===
            shannon_index = shannon_idx

            # === Feature 8: Rank_By_Abundance ===
            rank_by_abundance = taxon_rank.get(taxon, 0)

            feature_rows.append({
                'Taxon': taxon,
                'Function': function,
                'CLR_Abundance': round(clr_abundance, 4),
                'Match_Level_Score': match_level_score,
                'Host_Match_Weight_Max': round(host_weight_max, 4),
                'Evidence_Level_Max': evidence_lvl_max,
                'Adjusted_Score_Max': round(adj_score_max, 4),
                'DB_Literature_Count': db_literature_count,
                'Shannon_Index': round(shannon_index, 4),
                'Rank_By_Abundance': rank_by_abundance
            })

        if not feature_rows:
            return None

        feature_df = pd.DataFrame(feature_rows)

        # 按 Adjusted_Score_Max 排序
        feature_df = feature_df.sort_values('Adjusted_Score_Max', ascending=False)

        return feature_df

    def _propagate_probability_to_parents(self, func_results):
        """
        将子功能的概率传播到父功能

        规则：父功能概率 = max(自身概率, 所有子功能概率的最大值)
        """
        parent_map = self.func_hierarchy['parent_map']

        sorted_funcs = sorted(
            func_results.keys(),
            key=lambda f: parent_map.get(f, '') == '',
            reverse=True
        )

        for func in sorted_funcs:
            parent = parent_map.get(func)
            if parent and parent in func_results:
                child_prob = func_results[func].get('probability', 0)
                parent_prob = func_results[parent].get('probability', 0)
                func_results[parent]['probability'] = max(parent_prob, child_prob)

    def predict_with_details(self, input_file, output_prefix=None):
        """
        带详细信息的预测（兼容旧接口）

        Args:
            input_file: 标准化输入文件
            output_prefix: 输出前缀

        Returns:
            tuple: (summary_df, details_df)
        """
        result = self.predict(input_file, output_prefix)

        if not result:
            return None, None

        # 生成汇总表
        summary_df = result['predictions']

        # 生成明细表
        details_rows = []
        for (taxon, func_name), data in result['func_results'].items():
            for contrib in data['contributors']:
                details_rows.append({
                    'Taxon': taxon,
                    'Function': func_name,
                    'Combined_Probability': round(data['probability'], 4),
                    'P_Imputed': round(contrib['p_imputed'], 4),
                    'P_Host': round(contrib['p_host'], 4),
                    'P_Evidence': round(contrib['p_evidence'], 4),
                    'P_Abundance': round(contrib['p_abundance'], 4),
                    'CLR': round(contrib['clr_value'], 4),
                    'Evidence_Level': contrib['evidence_level'],
                    'DB_Host': contrib['db_host'],
                    'Match_Type': contrib['match_type']
                })

        details_df = pd.DataFrame(details_rows)

        if output_prefix:
            summary_path = f"{output_prefix}_summary.tsv"
            details_path = f"{output_prefix}_details.tsv"
            summary_df.to_csv(summary_path, sep='\t', index=False)
            details_df.to_csv(details_path, sep='\t', index=False)
            print(f"[Output] Summary: {summary_path}")
            print(f"[Output] Details: {details_path}")

        return summary_df, details_df


def main():
    parser = argparse.ArgumentParser(
        description="Probabilistic symbiont function predictor"
    )
    parser.add_argument(
        '-i', '--input',
        required=True,
        help="Input standardized file (Taxon | Abundance)"
    )
    parser.add_argument(
        '-d', '--db',
        required=True,
        help="Symbiont database (record_db.tsv)"
    )
    parser.add_argument(
        '-o', '--output',
        required=True,
        help="Output prefix"
    )
    parser.add_argument(
        '--host',
        default=None,
        help="Host latin name for phylogenetic matching"
    )

    args = parser.parse_args()

    predictor = RecordPredictorProbabilistic(
        db_path=args.db,
        user_host=args.host
    )

    predictor.predict(args.input, args.output)


if __name__ == "__main__":
    main()
