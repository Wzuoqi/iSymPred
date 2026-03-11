# Host Taxonomy Module Logs

**Module**: Host Taxonomy Query
**Status**: Production Ready

---

## 1. Version History

| Version | Date | Major Updates |
|---------|------|---------------|
| v2.2 | 2026-01-08 | Migrated from SQLite to ete3 (NCBI Taxonomy) |

---

## 2. Migration: SQLite → ete3

### Problem
- Local SQLite database (`insect_taxonomy.db`) was 50MB+
- Difficult to distribute with software package

### Solution
- Use `ete3` NCBITaxa for online NCBI Taxonomy queries
- Automatic download on first use (~200MB stored in user directory)

---

## 3. Advantages

| Aspect | Old (SQLite) | New (ete3) |
|--------|-------------|------------|
| Package Size | 50MB+ | <1MB |
| Data Updates | Manual | Automatic via `update_taxonomy_database()` |
| Coverage | Pre-collected insects | All NCBI Taxonomy species |
| Distribution | Bundle 50MB+ file | Auto-initialize on first run |

---

## 4. Technical Implementation

### Code Changes

```python
# Import
try:
    from ete3 import NCBITaxa
    NCBI_TAXA_AVAILABLE = True
except ImportError:
    NCBI_TAXA_AVAILABLE = False

# Query method
def _query_host_taxonomy_ete3(self, latin_name):
    name2taxid = self.ncbi.get_name_translator([latin_name])
    taxid = name2taxid[latin_name][0]
    lineage = self.ncbi.get_lineage(taxid)
    ranks = self.ncbi.get_rank(lineage)
    names = self.ncbi.get_taxid_translator(lineage)
    # Extract: order, family, genus, species
```

---

## 5. Usage

### Installation

```bash
pip install ete3
```

### Command

```bash
# No longer need --host-db parameter
python isympred/predictors/record_predictor.py \
    -i tests/data/test_data.tsv \
    -d isympred/database/symbiont_record/record_db.tsv \
    -o output.tsv \
    --host "Drosophila melanogaster"
```

### First Run Output

```
[Info] Using ete3 NCBITaxa for host taxonomy queries
Downloading taxdump.tar.gz from NCBI FTP...
Extracting taxonomy database...
[Host Taxonomy] Drosophila melanogaster -> Order: Diptera, Family: Drosophilidae, Genus: Drosophila
```

Database location: `~/.etetoolkit/taxa.sqlite`

---

## 6. Backward Compatibility

- `--host-db` parameter kept but deprecated
- Old commands still work (parameter ignored)
- Warning message shown when used

---

## 7. Performance

### Query Speed

| Method | First Query | Subsequent | Note |
|--------|-------------|------------|------|
| SQLite | ~10ms | ~10ms | Local, stable |
| ete3 | ~50ms | ~10ms | First needs network |

### Memory

- SQLite: +50MB
- ete3: +20MB

### Disk

- Old package: 50MB+
- New package: <1MB (user data: ~200MB in user home)

---

## 8. Troubleshooting

### Issue 1: ete3 not installed

**Solution**:
```bash
pip install ete3
```

### Issue 2: First download fails

**Solution**:
```python
from ete3 import NCBITaxa
ncbi = NCBITaxa()
ncbi.update_taxonomy_database()
```

### Issue 3: Species name not found

**Solution**:
1. Check spelling (use standard Latin name)
2. Try synonyms
3. Update NCBI Taxonomy database

---

## 9. Future Improvements

- Offline mode with pre-downloaded database
- Custom database support
- Smart query caching
- Batch query optimization

---

**Last Updated**: 2026-01-08
