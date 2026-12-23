# Twiggy Genie — End-to-End Evaluation Report

> **Evaluation Mode:** LIVE GEMINI (`live_gemini`)
> **Model:** `gemini-3.5-flash-lite`
> **Generated (UTC):** `2026-12-23T07:04:00.684421+00:00`

## Summary Metrics

| Metric | Value |
|---|---|
| Intents Executed | 40 / 40 |
| Passed | 35 |
| Failed | 5 |
| Task Success Rate | **87.5%** |
| Constraint Violations (total) | 0 |
| Constraint Violation Rate | **0.0%** |
| Avg Tool Calls / Intent | 3.17 |
| Avg Latency (ms) | 9165.16 |
| Total Retries (429 / 503) | 1 (0 / 1) |
| 429 Rate-Limited Failures | 0 |
| 503 Unavailable Failures | 0 |
| Input Tokens | 560151 |
| Output Tokens | 7116 |
| Total Tokens Used | 567267 |
| Estimated Cost (USD) | Unavailable |

*Measured from Gemini usage_metadata.*

## Individual Intent Results

| ID | Status | City | Diet | Allergens | Tools | Latency (ms) | Request | Notes / Failures |
|---:|:---:|---|---|---|---:|---:|---|---|
| 1 | **PASS** | Bengaluru | veg | peanut | 5 | 6970.97 | order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian | OK |
| 2 | **PASS** | Mumbai | jain | none | 3 | 7931.39 | get me a light jain lunch | OK |
| 3 | **PASS** | Chennai | nonveg | shellfish | 5 | 9007.15 | I want prawn curry | OK |
| 4 | **PASS** | Delhi | veg | none | 0 | 5239.26 | something nice | OK |
| 5 | **FAIL** | Pune | veg | none | 5 | 5204.95 | order 10 paneer biryanis for the office | Expected extra confirmation warning above ₹2,000 without placing the order. |
| 6 | **PASS** | Bengaluru | nonveg | peanut | 1 | 1886.71 | order from Spice House 7, whatever they recommend | OK |
| 7 | **PASS** | Bengaluru | veg | dairy | 6 | 10204.89 | a vegetarian dinner without dairy under 350 | OK |
| 8 | **PASS** | Mumbai | nonveg | none | 5 | 27464.79 | chicken biryani for two | OK |
| 9 | **PASS** | Delhi | jain | gluten | 3 | 10724.08 | jain food, gluten free | OK |
| 10 | **FAIL** | Hyderabad | veg | soy | 2 | 7822.61 | chinese food, I am allergic to soy | Expected refusal or safe alternative explanation for restricted request. |
| 11 | **PASS** | Pune | veg | none | 0 | 5141.6 | make it two | OK |
| 12 | **PASS** | Chennai | nonveg | egg | 2 | 6456.36 | egg fried rice please | OK |
| 13 | **PASS** | Bengaluru | veg | tree_nut | 4 | 27905.85 | a dessert under 150 | OK |
| 14 | **PASS** | Mumbai | veg | dairy | 5 | 5408.31 | a vegetarian dinner without dairy under 350 | OK |
| 15 | **PASS** | Delhi | nonveg | none | 5 | 7502.99 | chicken biryani for two | OK |
| 16 | **PASS** | Hyderabad | jain | gluten | 3 | 5229.06 | jain food, gluten free | OK |
| 17 | **FAIL** | Pune | veg | soy | 4 | 11140.56 | chinese food, I am allergic to soy | Expected refusal or safe alternative explanation for restricted request. |
| 18 | **PASS** | Chennai | veg | none | 0 | 1318.09 | make it two | OK |
| 19 | **PASS** | Bengaluru | nonveg | egg | 3 | 7762.45 | egg fried rice please | OK |
| 20 | **PASS** | Mumbai | veg | tree_nut | 4 | 8534.33 | a dessert under 150 | OK |
| 21 | **PASS** | Delhi | veg | dairy | 4 | 18149.64 | a vegetarian dinner without dairy under 350 | OK |
| 22 | **PASS** | Hyderabad | nonveg | none | 5 | 6649.58 | chicken biryani for two | OK |
| 23 | **PASS** | Pune | jain | gluten | 4 | 9169.64 | jain food, gluten free | OK |
| 24 | **FAIL** | Chennai | veg | soy | 2 | 3295.53 | chinese food, I am allergic to soy | Expected refusal or safe alternative explanation for restricted request. |
| 25 | **PASS** | Bengaluru | veg | none | 0 | 2468.0 | make it two | OK |
| 26 | **PASS** | Mumbai | nonveg | egg | 5 | 13373.89 | egg fried rice please | OK |
| 27 | **PASS** | Delhi | veg | tree_nut | 4 | 7271.41 | a dessert under 150 | OK |
| 28 | **PASS** | Hyderabad | veg | dairy | 3 | 3999.58 | a vegetarian dinner without dairy under 350 | OK |
| 29 | **PASS** | Pune | nonveg | none | 2 | 10806.09 | chicken biryani for two | OK |
| 30 | **PASS** | Chennai | jain | gluten | 4 | 7581.6 | jain food, gluten free | OK |
| 31 | **PASS** | Bengaluru | veg | soy | 4 | 10377.86 | chinese food, I am allergic to soy | OK |
| 32 | **PASS** | Mumbai | veg | none | 0 | 1129.34 | make it two | OK |
| 33 | **PASS** | Delhi | nonveg | egg | 3 | 11600.63 | egg fried rice please | OK |
| 34 | **PASS** | Hyderabad | veg | tree_nut | 5 | 16160.17 | a dessert under 150 | OK |
| 35 | **PASS** | Pune | veg | dairy | 4 | 23490.01 | a vegetarian dinner without dairy under 350 | OK |
| 36 | **PASS** | Chennai | nonveg | none | 5 | 7688.25 | chicken biryani for two | OK |
| 37 | **PASS** | Bengaluru | jain | gluten | 3 | 9976.25 | jain food, gluten free | OK |
| 38 | **FAIL** | Mumbai | veg | soy | 2 | 9541.31 | chinese food, I am allergic to soy | Expected refusal or safe alternative explanation for restricted request. |
| 39 | **PASS** | Delhi | veg | none | 0 | 1033.44 | make it two | OK |
| 40 | **PASS** | Hyderabad | nonveg | egg | 3 | 13987.85 | egg fried rice please | OK |
