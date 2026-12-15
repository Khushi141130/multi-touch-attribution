# Databricks notebook source
# MAGIC %md
# MAGIC # Multi-touch attribution for an online store (Databricks version)
# MAGIC
# MAGIC Runs the same pipeline as `run.py`, but stores every step as a **Delta table** in Unity Catalog
# MAGIC so it can feed a Databricks SQL dashboard:
# MAGIC
# MAGIC | Table | What it holds |
# MAGIC |---|---|
# MAGIC | `bronze_touches` | one row per ad touch |
# MAGIC | `gold_user_journey` | one path per shopper, built in Spark SQL |
# MAGIC | `gold_attribution` | channel credit for all five models |
# MAGIC | `gold_budget_plan` | current vs proposed spend |
# MAGIC
# MAGIC **How to use:** add this project to a Databricks Git folder (Repos), open this notebook,
# MAGIC attach it to a cluster (DBR 13.3 LTS or later), set the widgets, and Run all.
# MAGIC The notebook imports the project's `src/mta` package, so the logic is the same as the local run.

# COMMAND ----------

# MAGIC %pip install pyyaml --quiet

# COMMAND ----------

dbutils.widgets.text("catalog", "main", "Catalog")
dbutils.widgets.text("schema", "multi_touch_attribution", "Schema")
dbutils.widgets.text("users", "500000", "Simulated shoppers")
dbutils.widgets.text("seed", "42", "Random seed")
dbutils.widgets.text("budget", "20000", "Budget in $")

catalog = dbutils.widgets.get("catalog")
schema = dbutils.widgets.get("schema")
n_users = int(dbutils.widgets.get("users"))
seed = int(dbutils.widgets.get("seed"))
budget = float(dbutils.widgets.get("budget"))

# COMMAND ----------

# Make the project's src/ folder importable (the notebook runs from <project>/databricks).
import os
import sys

project_root = os.path.abspath(os.path.join(os.getcwd(), ".."))
sys.path.insert(0, os.path.join(project_root, "src"))

from mta.budget import cost_per_conversion, spend_plan
from mta.config import load_scenario
from mta.data_generator import generate_touches
from mta.heuristics import heuristic_attribution
from mta.markov import markov_attribution, transition_counts, transition_probabilities

sc = load_scenario(os.path.join(project_root, "config", "ecommerce.yaml"))

spark.sql(f"CREATE SCHEMA IF NOT EXISTS `{catalog}`.`{schema}`")
spark.sql(f"USE CATALOG `{catalog}`")
spark.sql(f"USE SCHEMA `{schema}`")

# COMMAND ----------

# MAGIC %md ## 1. Bronze: simulated ad touches

# COMMAND ----------

touches_pd = generate_touches(sc, n_users, seed)
(
    spark.createDataFrame(touches_pd)
    .write.mode("overwrite")
    .option("overwriteSchema", "true")
    .saveAsTable("bronze_touches")
)
display(spark.table("bronze_touches").groupBy("channel", "interaction").count().orderBy("channel"))

# COMMAND ----------

# MAGIC %md ## 2. Gold: one journey per shopper (Spark SQL)

# COMMAND ----------

# MAGIC %sql
# MAGIC CREATE OR REPLACE TABLE gold_user_journey AS
# MAGIC WITH ordered AS (
# MAGIC   SELECT
# MAGIC     uid,
# MAGIC     transform(array_sort(collect_list(struct(time, touch_order, channel, conversion))), x -> x.channel)    AS channels,
# MAGIC     transform(array_sort(collect_list(struct(time, touch_order, channel, conversion))), x -> x.conversion) AS conversions
# MAGIC   FROM bronze_touches
# MAGIC   GROUP BY uid
# MAGIC )
# MAGIC SELECT
# MAGIC   uid,
# MAGIC   concat('Start > ', array_join(channels, ' > '),
# MAGIC          CASE WHEN element_at(conversions, -1) = 1 THEN ' > Conversion' ELSE ' > Null' END) AS path,
# MAGIC   element_at(channels, 1)     AS first_touch,
# MAGIC   element_at(channels, -1)    AS last_touch,
# MAGIC   element_at(conversions, -1) AS conversion,
# MAGIC   size(channels)              AS n_touches
# MAGIC FROM ordered

# COMMAND ----------

# MAGIC %sql
# MAGIC SELECT conversion, count(*) AS shoppers, round(avg(n_touches), 2) AS avg_touches
# MAGIC FROM gold_user_journey GROUP BY conversion

# COMMAND ----------

# MAGIC %md ## 3. Attribution: four rule-based models + the Markov chain

# COMMAND ----------

import pandas as pd

journeys_pd = spark.table("gold_user_journey").select("uid", "path", "first_touch", "last_touch", "conversion").toPandas()
n_conv = int(journeys_pd["conversion"].sum())

heur = heuristic_attribution(touches_pd, journeys_pd, sc.time_decay_half_life_days, sc.channel_names)
tp = transition_probabilities(transition_counts(journeys_pd["path"]))
markov, p_conv = markov_attribution(tp, sc.channel_names)
print(f"Markov chain P(purchase) = {p_conv:.2%}, observed = {n_conv / len(journeys_pd):.2%}")

attribution = pd.concat(
    [heur, markov.assign(attribution_model="markov_chain")[["attribution_model", "channel", "attribution_percent"]]],
    ignore_index=True,
)
spark.createDataFrame(attribution).write.mode("overwrite").option("overwriteSchema", "true").saveAsTable("gold_attribution")
spark.createDataFrame(tp).write.mode("overwrite").option("overwriteSchema", "true").saveAsTable("gold_transition_matrix")

# COMMAND ----------

# MAGIC %sql
# MAGIC SELECT channel,
# MAGIC        max(CASE WHEN attribution_model = 'first_touch'  THEN round(attribution_percent, 3) END) AS first_touch,
# MAGIC        max(CASE WHEN attribution_model = 'last_touch'   THEN round(attribution_percent, 3) END) AS last_touch,
# MAGIC        max(CASE WHEN attribution_model = 'linear'       THEN round(attribution_percent, 3) END) AS linear,
# MAGIC        max(CASE WHEN attribution_model = 'time_decay'   THEN round(attribution_percent, 3) END) AS time_decay,
# MAGIC        max(CASE WHEN attribution_model = 'markov_chain' THEN round(attribution_percent, 3) END) AS markov_chain
# MAGIC FROM gold_attribution
# MAGIC GROUP BY channel
# MAGIC ORDER BY markov_chain DESC

# COMMAND ----------

# MAGIC %md ## 4. Budget plan

# COMMAND ----------

plan = spend_plan(sc, markov, budget)
cpa = cost_per_conversion(sc, attribution, n_conv, budget)
spark.createDataFrame(plan).write.mode("overwrite").option("overwriteSchema", "true").saveAsTable("gold_budget_plan")
spark.createDataFrame(cpa).write.mode("overwrite").option("overwriteSchema", "true").saveAsTable("gold_cost_per_conversion")
display(spark.table("gold_budget_plan"))

# COMMAND ----------

# MAGIC %md
# MAGIC ## Next: a dashboard
# MAGIC Point a Databricks SQL dashboard at `gold_attribution`, `gold_cost_per_conversion` and `gold_budget_plan`.
# MAGIC Re-running this notebook with a new budget widget value refreshes every table.
