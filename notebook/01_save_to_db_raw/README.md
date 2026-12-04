# Step 1: Store the raw data

Data is stored **exactly as downloaded** (no cleaning). Connection details come from `config` + `.env`.

| Notebook | Owner | From | To | Records |
|---|---|---|---|---|
| `student1_raw_meat_production.ipynb` | Student 1 | `ireland_meat_production_monthly_cso.csv` | PostgreSQL raw → table `raw_meat_production` | 12,420 rows |
| `student2_raw_vegetable_production.ipynb` | Student 2 | `ireland_vegitable_production_Yearly_cso.csv` | PostgreSQL raw → table `raw_vegetable_production` | 2,573 rows |
| `student3_raw_trade_json_to_mongodb.ipynb` | Student 3 | Eurostat API → `json/*.json` (52 files, meat + vegetable, 2000–2025) | MongoDB → collection `raw_trade_json` | 52 documents |

Next step: `../02_save_to_db_clean/` cleans each dataset and saves it to the clean PostgreSQL database.
