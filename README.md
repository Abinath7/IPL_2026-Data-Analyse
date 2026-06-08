# IPL 2026 Data Analysis & Visualization Pipeline

This project provides an automated ETL (Extract, Transform, Load) pipeline to ingest, clean, and map raw IPL 2026 data into a MySQL database, which is then connected to Power BI for creating rich, interactive visualization dashboards.

* **Data Source**: Raw data collected from **ESPN Cricinfo**.
* **Data Cleaning**: Preprocessing and cleaning performed using **Google Colab**.

## Project Architecture

```mermaid
graph TD
    A[ESPN Cricinfo Raw Data] -->|Google Colab| B(Cleaned CSV Data)
    B -->|load_Dimension.py| C(Python ETL Script)
    C -->|SQLAlchemy / PyMySQL| D[MySQL Database: ipl_2026]
    D -->|DirectQuery / Import| E[Power BI Desktop]
    E -->|Visualizations| F[Interactive Dashboard]
```

---

## 1. Data Collection & ETL Pipeline (Python -> MySQL)

The pipeline is managed by the main loading script:
* **[load_Dimension.py](file:///d:/Abi/IPL2026/ipl_loadData/load_Dimension.py)**: A Python script that orchestrates the truncate-and-load pipeline.

### Core ETL Features
* **Automated Table Truncation**: Safeguards foreign key constraints by toggling checks off/on during execution to ensure fresh data loads without dropping DB tables.
* **Smart Team and Venue Resolution**: Converts full team names (e.g., `"Punjab Kings"`) and shorthand codes (e.g., `"PBKS"`) case-insensitively into standardized codes to prevent missing data.
* **Auto Schema-Alignment**: Dynamically filters DataFrame columns to strictly match MySQL table definitions before appending data.

### Database Setup & Run
1. Make sure your local MySQL instance is running and has the database `ipl_2026` initialized.
2. Install Python dependencies:
   ```bash
   pip install pandas sqlalchemy pymysql
   ```
3. Run the loading script:
   ```bash
   python load_Dimension.py
   ```

---

## 2. Connecting MySQL to Power BI

To create your visual dashboard, follow these steps:

### Step 1: Install MySQL Connector
Make sure you have the **MySQL Connector/NET** installed on your system so Power BI can communicate with MySQL. You can download it from the official [MySQL Downloads](https://dev.mysql.com/downloads/connector/net/) page.

### Step 2: Ingest Data into Power BI
1. Open **Power BI Desktop**.
2. Click on **Get Data** -> **More...** -> search for **MySQL database** and click **Connect**.
3. In the dialog:
   * **Server**: `localhost` (or your MySQL host IP)
   * **Database**: `ipl_2026`
4. Select your preferred Data Connectivity mode:
   * **Import**: Loads a copy of the database into Power BI (recommended for faster calculations and full DAX support).
   * **DirectQuery**: Queries MySQL database directly in real-time (best if data updates frequently).
5. Enter credentials (if using root with no password, select **Database** tab, enter username `root` and leave password blank).
6. Under **Navigator**, select all the tables:
   * `dim_teams`, `dim_players`, `dim_venues`
   * `fact_matches`, `fact_scorecards`, `fact_batting`, `fact_bowling`
   * `summary_points`
7. Click **Load**.

### Step 3: Configure Data Relationships (Model View)
Power BI will automatically detect most relations, but you should verify them in the **Model View**:
* Connect `dim_teams.team_code` to:
  * `fact_matches.team1_code`
  * `fact_matches.team2_code`
  * `fact_matches.winner_code`
  * `dim_players.team_code`
* Connect `dim_venues.venue_id` to `fact_matches.venue_id`.
* Connect `dim_players.player_id` to `fact_batting.player_id` and `fact_bowling.player_id`.

---

## 3. Creating Visual Dashboards

Once relationships are set up, you can design visuals in Power BI:
1. **Points Table Leaderboard**: Use a table/matrix visual mapped with `summary_points` columns (`team_code`, `points`, `nrr`, `won`, `lost`).
2. **Venue Analysis**: Use a map or bar chart visualization showing matches won per venue (`dim_venues` and `fact_matches`).
3. **Player Statistics**:
   * Create a scatter plot comparing batting average (`fact_batting.batting_average`) vs batting strike rate.
   * Add a bar chart showing top wicket-takers (`fact_bowling.runs_conceded` and wickets).
4. **Team Win Comparison**: Create a pie/donut chart showing overall match wins by team (`fact_matches.winner_code`).
