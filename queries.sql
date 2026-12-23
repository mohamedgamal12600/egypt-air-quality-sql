-- Analytical queries for air_quality.db
-- Each statement is separated by a semicolon and starts with a "-- Q" title line.
-- run_queries.py executes them in order and writes results.md.

-- Q1 | Coverage check: how many days each city has, and the overall level
SELECT c.city,
       COUNT(*)                       AS days,
       MIN(d.date)                    AS first_day,
       MAX(d.date)                    AS last_day,
       ROUND(AVG(d.pm2_5), 1)         AS avg_pm2_5
FROM daily_air d
JOIN cities c ON c.city_id = d.city_id
GROUP BY c.city
ORDER BY avg_pm2_5 DESC;

-- Q2 | Annual mean PM2.5 per city, against the WHO annual guideline of 5 ug/m3
SELECT c.city,
       strftime('%Y', d.date)                            AS year,
       ROUND(AVG(d.pm2_5), 1)                            AS avg_pm2_5,
       t.limit_value                                     AS who_annual_limit,
       ROUND(AVG(d.pm2_5) / t.limit_value, 1)            AS times_who_limit
FROM daily_air d
JOIN cities c      ON c.city_id = d.city_id
JOIN thresholds t  ON t.column_name = 'pm2_5' AND t.basis = 'annual'
GROUP BY c.city, year
ORDER BY year, avg_pm2_5 DESC;

-- Q3 | Share of days above the WHO 24-hour PM2.5 guideline (15 ug/m3)
SELECT c.city,
       strftime('%Y', d.date) AS year,
       COUNT(*)                                                          AS days,
       SUM(CASE WHEN d.pm2_5 > t.limit_value THEN 1 ELSE 0 END)          AS days_over_limit,
       ROUND(100.0 * SUM(CASE WHEN d.pm2_5 > t.limit_value THEN 1 ELSE 0 END) / COUNT(*), 1) AS pct_over_limit
FROM daily_air d
JOIN cities c     ON c.city_id = d.city_id
JOIN thresholds t ON t.column_name = 'pm2_5' AND t.basis = '24-hour'
GROUP BY c.city, year
ORDER BY year, pct_over_limit DESC;

-- Q4 | The ten worst days in Cairo
SELECT d.date,
       d.pm2_5,
       d.pm10,
       d.no2
FROM daily_air d
JOIN cities c ON c.city_id = d.city_id
WHERE c.city = 'Cairo'
ORDER BY d.pm2_5 DESC
LIMIT 10;

-- Q5 | Seasonality: average PM2.5 by calendar month, all three cities
SELECT strftime('%m', d.date) AS month,
       ROUND(AVG(d.pm2_5), 1) AS avg_pm2_5,
       ROUND(AVG(d.pm10), 1)  AS avg_pm10,
       COUNT(*)               AS days
FROM daily_air d
GROUP BY month
ORDER BY month;

-- Q6 | Cairo's worst seven-day stretch, using a rolling average window
WITH rolling AS (
    SELECT d.date,
           d.pm2_5,
           ROUND(AVG(d.pm2_5) OVER (
               ORDER BY d.date
               ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
           ), 1) AS rolling_7d
    FROM daily_air d
    JOIN cities c ON c.city_id = d.city_id
    WHERE c.city = 'Cairo'
)
SELECT date, pm2_5, rolling_7d
FROM rolling
WHERE rolling_7d IS NOT NULL
ORDER BY rolling_7d DESC
LIMIT 5;

-- Q7 | Year-over-year change in annual mean PM2.5, per city
WITH yearly AS (
    SELECT c.city,
           strftime('%Y', d.date) AS year,
           AVG(d.pm2_5)           AS avg_pm2_5
    FROM daily_air d
    JOIN cities c ON c.city_id = d.city_id
    GROUP BY c.city, year
)
SELECT city,
       year,
       ROUND(avg_pm2_5, 1)                                        AS avg_pm2_5,
       ROUND(avg_pm2_5 - LAG(avg_pm2_5) OVER (PARTITION BY city ORDER BY year), 1) AS change_vs_prev_year
FROM yearly
ORDER BY city, year;

-- Q8 | Rank the cities by PM2.5 within each year
SELECT year,
       city,
       avg_pm2_5,
       RANK() OVER (PARTITION BY year ORDER BY avg_pm2_5 DESC) AS rank_in_year
FROM (
    SELECT strftime('%Y', d.date) AS year,
           c.city,
           ROUND(AVG(d.pm2_5), 1) AS avg_pm2_5
    FROM daily_air d
    JOIN cities c ON c.city_id = d.city_id
    GROUP BY year, c.city
)
ORDER BY year, rank_in_year;

-- Q9 | Winter (Dec-Feb) against summer (Jun-Aug), per city
SELECT c.city,
       ROUND(AVG(CASE WHEN strftime('%m', d.date) IN ('12', '01', '02') THEN d.pm2_5 END), 1) AS winter_pm2_5,
       ROUND(AVG(CASE WHEN strftime('%m', d.date) IN ('06', '07', '08') THEN d.pm2_5 END), 1) AS summer_pm2_5
FROM daily_air d
JOIN cities c ON c.city_id = d.city_id
GROUP BY c.city
ORDER BY winter_pm2_5 DESC;

-- Q10 | Days above the WHO 24-hour PM10 guideline (45 ug/m3)
SELECT c.city,
       COUNT(*)                                                    AS days,
       SUM(CASE WHEN d.pm10 > t.limit_value THEN 1 ELSE 0 END)     AS days_over_limit,
       ROUND(MAX(d.pm10), 1)                                       AS worst_day_pm10
FROM daily_air d
JOIN cities c     ON c.city_id = d.city_id
JOIN thresholds t ON t.column_name = 'pm10' AND t.basis = '24-hour'
GROUP BY c.city
ORDER BY days_over_limit DESC;

-- Q11 | NO2: annual mean per city against the WHO annual guideline (10 ug/m3)
SELECT c.city,
       strftime('%Y', d.date) AS year,
       ROUND(AVG(d.no2), 1)   AS avg_no2,
       ROUND(AVG(d.no2) / t.limit_value, 1) AS times_who_annual_limit
FROM daily_air d
JOIN cities c     ON c.city_id = d.city_id
JOIN thresholds t ON t.column_name = 'no2' AND t.basis = 'annual'
GROUP BY c.city, year
ORDER BY year, avg_no2 DESC;
