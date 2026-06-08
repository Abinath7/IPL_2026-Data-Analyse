import pandas as pd
from sqlalchemy import create_engine, text
import os

# ── Config ────────────────────────────────────────────────────────
DATA_DIR = r"D:\Abi\IPL2026\ipl_cleaned_data"
engine   = create_engine("mysql+pymysql://root:@localhost/ipl_2026")

# ── Helper ────────────────────────────────────────────────────────
def safe_load(df, table_name):
    """Truncate existing rows then append fresh data — never drops table."""
    with engine.begin() as conn:
        conn.execute(text("SET FOREIGN_KEY_CHECKS = 0"))
        conn.execute(text(f"TRUNCATE TABLE {table_name}"))
        conn.execute(text("SET FOREIGN_KEY_CHECKS = 1"))
    df.to_sql(table_name, engine, if_exists="append", index=False)
    print(f"✅ {table_name:<25} {len(df)} rows loaded")

def align_df_to_table(df, table):
    """Return a copy of df with only columns that exist in DB table."""
    with engine.connect() as conn:
        try:
            cols_res = conn.execute(text(
                "SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = :t"), {"t": table}
            )
            existing_cols = [r[0] for r in cols_res.fetchall()]
        except Exception:
            existing_cols = list(df.columns)
    keep = [c for c in df.columns if c in existing_cols]
    return df[keep].copy()

# ═══════════════════════════════════════════════════════════════════
# STEP 1 — DIMENSION TABLES
# ═══════════════════════════════════════════════════════════════════
print("\n── Step 1: Dimension tables ──────────────────────────────")

# dim_teams
teams = align_df_to_table(pd.read_csv(os.path.join(DATA_DIR, "teams_clean.csv")), "dim_teams")
safe_load(teams, "dim_teams")

# dim_players  — rename 'team' → 'team_code' to match DB schema
players = pd.read_csv(os.path.join(DATA_DIR, "players_clean.csv"))
players = players.rename(columns={
    "team": "team_code",
})
players = align_df_to_table(players, "dim_players")
safe_load(players, "dim_players")

# dim_venues
venues = align_df_to_table(pd.read_csv(os.path.join(DATA_DIR, "venues_clean.csv")), "dim_venues")
safe_load(venues, "dim_venues")

# ═══════════════════════════════════════════════════════════════════
# STEP 2 — FACT TABLES
# ═══════════════════════════════════════════════════════════════════
print("\n── Step 2: Fact tables ───────────────────────────────────")

# fact_batting — rename CSV columns → DB column names
batting = pd.read_csv(os.path.join(DATA_DIR, "batting_stats_clean.csv"))
batting = batting.rename(columns={
    "team":      "team_code",
    "matches":   "matches_played",
    "not_out":   "not_out",
    "average":   "batting_average",
    "centuries": "hundreds",
})
batting = align_df_to_table(batting, "fact_batting")
safe_load(batting, "fact_batting")

# fact_bowling — rename CSV columns → DB column names
bowling = pd.read_csv(os.path.join(DATA_DIR, "bowling_stats_clean.csv"))
bowling = bowling.rename(columns={
    "team":    "team_code",
    "matches": "matches_played",
    "runs":    "runs_conceded",
    "average": "bowling_average",
    "bbi":     "best_bowling",
})
bowling = align_df_to_table(bowling, "fact_bowling")
safe_load(bowling, "fact_bowling")

# fact_matches — read raw CSV, enrich with codes AFTER dims are loaded
matches = pd.read_csv(os.path.join(DATA_DIR, "matches_clean.csv"))

# Build lookup tables from MySQL (dims already loaded above)
with engine.connect() as conn:
    team_df = pd.read_sql("SELECT team_code, team_name FROM dim_teams", conn)
    team_map = {}
    for _, row in team_df.iterrows():
        code = str(row["team_code"]).strip()
        name = str(row["team_name"]).strip()
        team_map[code.lower()] = code
        team_map[name.lower()] = code
    venue_df = pd.read_sql("SELECT venue_id, venue_name, city FROM dim_venues", conn)
    venue_map_name = venue_df.set_index("venue_name")["venue_id"].to_dict()
    venue_map_city = venue_df.set_index("city")["venue_id"].to_dict()

def to_code(val):
    """Return team code if valid, else None."""
    if pd.isna(val):
        return None
    s = str(val).strip().lower()
    return team_map.get(s, None)

matches["team1_code"]  = matches["team1"].apply(to_code)
matches["team2_code"]  = matches["team2"].apply(to_code)
matches["winner_code"] = matches["winner"].apply(to_code)
def map_venue_val(v):
    if pd.isna(v):
        return None
    s = str(v).strip()
    # exact name
    if s in venue_map_name:
        return venue_map_name[s]
    # exact city
    if s in venue_map_city:
        return venue_map_city[s]
    # try case-insensitive matching against venue_name
    for name, vid in venue_map_name.items():
        if s.lower() in name.lower() or name.lower() in s.lower():
            return vid
    return None

matches["venue_id"]    = matches["venue"].apply(map_venue_val)

if "win_margin" in matches.columns:
    matches = matches.rename(columns={"win_margin": "result_margin"})

# Drop raw name columns — DB only stores codes/ids
matches = matches.drop(columns=["team1", "team2", "winner", "venue"], errors="ignore")
# align to DB columns before saving
matches = align_df_to_table(matches, "fact_matches")
safe_load(matches, "fact_matches")

# fact_scorecards
scorecards = pd.read_csv(os.path.join(DATA_DIR, "scorecards_clean.csv"))
scorecards["toss_winner"] = scorecards["toss_winner"].apply(to_code)
scorecards = align_df_to_table(scorecards, "fact_scorecards")
safe_load(scorecards, "fact_scorecards")

# ═══════════════════════════════════════════════════════════════════
# STEP 3 — SUMMARY TABLES
# ═══════════════════════════════════════════════════════════════════
print("\n── Step 3: Summary tables ────────────────────────────────")

points = align_df_to_table(pd.read_csv(os.path.join(DATA_DIR, "points_table.csv")), "summary_points")
safe_load(points, "summary_points")

# ═══════════════════════════════════════════════════════════════════
# STEP 4 — NULL CHECK
# ═══════════════════════════════════════════════════════════════════
print("\n── Step 4: NULL check ────────────────────────────────────")

checks = {
    "dim_teams":    ["team_id",   "team_code",   "team_name"],
    "dim_players":  ["player_id", "team_code",   "role"],
    "dim_venues":   ["venue_id",  "venue_name",  "city"],
    "fact_batting": ["player_id", "matches_played", "batting_average", "hundreds"],
    "fact_bowling": ["player_id", "matches_played", "runs_conceded",   "bowling_average"],
    "fact_matches": ["match_id",  "team1_code",  "team2_code", "venue_id"],
}

all_ok = True
with engine.connect() as conn:
    for table, cols in checks.items():
        for col in cols:
            try:
                n = conn.execute(
                    text(f"SELECT COUNT(*) FROM {table} WHERE {col} IS NULL")
                ).scalar()
                status = "✅" if n == 0 else "❌"
                if n > 0:
                    all_ok = False
                print(f"  {status} {table}.{col:<25} {n} NULLs")
            except Exception as e:
                print(f"  ⚠️  {table}.{col} — could not check: {e}")

# ═══════════════════════════════════════════════════════════════════
# STEP 5 — ROW COUNT VERIFICATION
# ═══════════════════════════════════════════════════════════════════
print("\n── Step 5: Row count verification ───────────────────────")

tables = [
    "dim_teams", "dim_players", "dim_venues",
    "fact_batting", "fact_bowling", "fact_matches",
    "fact_scorecards", "summary_points"
]

with engine.connect() as conn:
    for table in tables:
        try:
            n = conn.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar()
            print(f"  📋 {table:<25} {n} rows")
        except Exception as e:
            print(f"  ⚠️  {table} — {e}")

# ═══════════════════════════════════════════════════════════════════
print("\n" + "═" * 50)
if all_ok:
    print("🎉 All tables loaded successfully — zero NULLs!")
else:
    print("⚠️  Some NULLs found — check column mappings above.")
print("═" * 50)