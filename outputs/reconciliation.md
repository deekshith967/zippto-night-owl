# Python and SQL reconciliation of the 12 answers

Written by `python -m nightowl.pipeline answers`. Do not edit it by hand.

**12 of 12 questions agree**, over 102 values. Counts and names must be equal. Amounts and ratios may differ by 0.000001 at most. An empty value matches only an empty value.

Python and SQL both start from the supplied files, and each cleans the orders with its own code: `nightowl/clean.py` and `sql/tables.sql`. The two sets of cleaned orders are compared row by row, in every column that the queries read: 0 rows differ. Both follow the same approved rules, so this report cannot show that a rule itself is right.

## Question 1

Query: `sql/q01.sql`.

| Row | Value | Python | SQL | Agree |
|---|---|---:|---:|---|
| All | delivered_orders | 316,981 | 316,981 | yes |

## Question 2

Query: `sql/q02.sql`.

| Row | Value | Python | SQL | Agree |
|---|---|---:|---:|---|
| Bengaluru | city_rank | 1 | 1 | yes |
| Mumbai | city_rank | 2 | 2 | yes |
| Gurugram | city_rank | 3 | 3 | yes |
| Hyderabad | city_rank | 4 | 4 | yes |
| Bengaluru | city | Bengaluru | Bengaluru | yes |
| Mumbai | city | Mumbai | Mumbai | yes |
| Gurugram | city | Gurugram | Gurugram | yes |
| Hyderabad | city | Hyderabad | Hyderabad | yes |
| Bengaluru | gmv | 32,768,928.6999999993 | 32,768,928.6999999993 | yes |
| Mumbai | gmv | 29,750,190.0000000000 | 29,750,190.0000000000 | yes |
| Gurugram | gmv | 17,351,666.9200000018 | 17,351,666.9200000018 | yes |
| Hyderabad | gmv | 17,133,019.8200000003 | 17,133,019.8200000003 | yes |
| Bengaluru | refunds | 645,156.9600000000 | 645,156.9600000000 | yes |
| Mumbai | refunds | 586,162.5100000000 | 586,162.5100000000 | yes |
| Gurugram | refunds | 334,294.2600000000 | 334,294.2600000000 | yes |
| Hyderabad | refunds | 317,167.3000000000 | 317,167.3000000000 | yes |
| Bengaluru | net_gmv | 32,123,771.7399999984 | 32,123,771.7399999984 | yes |
| Mumbai | net_gmv | 29,164,027.4899999984 | 29,164,027.4899999984 | yes |
| Gurugram | net_gmv | 17,017,372.6600000001 | 17,017,372.6600000001 | yes |
| Hyderabad | net_gmv | 16,815,852.5199999996 | 16,815,852.5199999996 | yes |

## Question 3

Query: `sql/q03.sql`.

| Row | Value | Python | SQL | Agree |
|---|---|---:|---:|---|
| All | night_orders | 29,343 | 29,343 | yes |
| All | all_orders | 173,726 | 173,726 | yes |
| All | night_share_pct | 16.8903906151 | 16.8903906151 | yes |

## Question 4

Query: `sql/q04.sql`.

| Row | Value | Python | SQL | Agree |
|---|---|---:|---:|---|
| night | period | night | night | yes |
| day | period | day | day | yes |
| night | orders | 29,343 | 29,343 | yes |
| day | orders | 144,383 | 144,383 | yes |
| night | gmv | 13,940,154.2599999998 | 13,940,154.2599999998 | yes |
| day | gmv | 83,063,651.1800000072 | 83,063,651.1800000072 | yes |
| night | average_order_value | 475.0759724636 | 475.0759724636 | yes |
| day | average_order_value | 575.3007707279 | 575.3007707279 | yes |

## Question 5

Query: `sql/q05.sql`.

| Row | Value | Python | SQL | Agree |
|---|---|---:|---:|---|
| night | period | night | night | yes |
| day | period | day | day | yes |
| night | orders | 29,343 | 29,343 | yes |
| day | orders | 144,383 | 144,383 | yes |
| night | on_time_orders | 23,566 | 23,566 | yes |
| day | on_time_orders | 96,136 | 96,136 | yes |
| night | on_time_pct | 80.3121698531 | 80.3121698531 | yes |
| day | on_time_pct | 66.5840161238 | 66.5840161238 | yes |

## Question 6

Query: `sql/q06.sql`.

| Row | Value | Python | SQL | Agree |
|---|---|---:|---:|---|
| night | period | night | night | yes |
| day | period | day | day | yes |
| night | basis | after night store cost | after night store cost | yes |
| day | basis | before store costs | before store costs | yes |
| night | orders | 29,343 | 29,343 | yes |
| day | orders | 144,383 | 144,383 | yes |
| night | contribution_before_store_cost | 1,429,286.5704000001 | 1,429,286.5704000001 | yes |
| day | contribution_before_store_cost | 14,030,313.7591999993 | 14,030,313.7591999993 | yes |
| night | night_store_cost | 2,060,800.0000000000 | 2,060,800.0000000000 | yes |
| day | night_store_cost | empty | empty | yes |
| night | margin_per_order | -21.5217745152 | -21.5217745152 | yes |
| day | margin_per_order | 97.1742778527 | 97.1742778527 | yes |
| night | after_22pct_refunds_per_order | -24.3633251951 | -24.3633251951 | yes |
| day | after_22pct_refunds_per_order | 94.8829263431 | 94.8829263431 | yes |
| night | after_100pct_refunds_per_order | -34.4379139693 | -34.4379139693 | yes |
| day | after_100pct_refunds_per_order | 86.7590437184 | 86.7590437184 | yes |

## Question 7

Query: `sql/q07.sql`.

| Row | Value | Python | SQL | Agree |
|---|---|---:|---:|---|
| Hyderabad | margin_rank | 1 | 1 | yes |
| Gurugram | margin_rank | 2 | 2 | yes |
| Mumbai | margin_rank | 3 | 3 | yes |
| Bengaluru | margin_rank | 4 | 4 | yes |
| Hyderabad | city | Hyderabad | Hyderabad | yes |
| Gurugram | city | Gurugram | Gurugram | yes |
| Mumbai | city | Mumbai | Mumbai | yes |
| Bengaluru | city | Bengaluru | Bengaluru | yes |
| Hyderabad | orders | 5,061 | 5,061 | yes |
| Gurugram | orders | 5,239 | 5,239 | yes |
| Mumbai | orders | 8,973 | 8,973 | yes |
| Bengaluru | orders | 10,070 | 10,070 | yes |
| Hyderabad | margin | -263,896.1744000000 | -263,896.1744000000 | yes |
| Gurugram | margin | -265,379.9518000000 | -265,379.9518000000 | yes |
| Mumbai | margin | -84,421.5806000000 | -84,421.5806000000 | yes |
| Bengaluru | margin | -17,815.7228000000 | -17,815.7228000000 | yes |
| Hyderabad | margin_per_order | -52.1430891919 | -52.1430891919 | yes |
| Gurugram | margin_per_order | -50.6546958962 | -50.6546958962 | yes |
| Mumbai | margin_per_order | -9.4084008247 | -9.4084008247 | yes |
| Bengaluru | margin_per_order | -1.7691879643 | -1.7691879643 | yes |

## Question 8

Query: `sql/q08.sql`.

| Row | Value | Python | SQL | Agree |
|---|---|---:|---:|---|
| All | night_customers | 8,968 | 8,968 | yes |
| All | repeat_customers | 7,687 | 7,687 | yes |
| All | repeat_rate_pct | 85.7158786798 | 85.7158786798 | yes |

## Question 9

Query: `sql/q09.sql`.

| Row | Value | Python | SQL | Agree |
|---|---|---:|---:|---|
| night | period | night | night | yes |
| day | period | day | day | yes |
| night | gmv | 13,940,154.2599999998 | 13,940,154.2599999998 | yes |
| day | gmv | 83,063,651.1800000072 | 83,063,651.1800000072 | yes |
| night | refunds | 378,998.2800000000 | 378,998.2800000000 | yes |
| day | refunds | 1,503,782.7500000000 | 1,503,782.7500000000 | yes |
| night | refund_rate_pct | 2.7187524107 | 2.7187524107 | yes |
| day | refund_rate_pct | 1.8103980846 | 1.8103980846 | yes |
| night | rate_by_refund_time_pct | 3.6339214800 | 3.6339214800 | yes |
| day | rate_by_refund_time_pct | 1.6568098686 | 1.6568098686 | yes |

## Question 10

Query: `sql/q10.sql`.

| Row | Value | Python | SQL | Agree |
|---|---|---:|---:|---|
| All | raw_rows | 340,249 | 340,249 | yes |
| All | different_order_ids | 336,547 | 336,547 | yes |
| All | duplicate_rows | 3,702 | 3,702 | yes |
| All | if_tests_removed_first | 3,685 | 3,685 | yes |
| All | exact_copies_only | 1,133 | 1,133 | yes |

## Question 11

Query: `sql/q11.sql`.

| Row | Value | Python | SQL | Agree |
|---|---|---:|---:|---|
| All | utc_rows | 102,224 | 102,224 | yes |

## Question 12

Query: `sql/q12.sql`.

| Row | Value | Python | SQL | Agree |
|---|---|---:|---:|---|
| All | free_users | 21,098 | 21,098 | yes |
| All | free_night_orders | 15,754 | 15,754 | yes |
| All | free_orders_per_user | 0.7467058489 | 0.7467058489 | yes |
| All | control_users | 20,902 | 20,902 | yes |
| All | control_night_orders | 13,589 | 13,589 | yes |
| All | control_orders_per_user | 0.6501291742 | 0.6501291742 | yes |
| All | lift_pct | 14.8549978189 | 14.8549978189 | yes |
