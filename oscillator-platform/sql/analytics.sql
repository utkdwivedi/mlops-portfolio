SELECT strftime('%Y-%m-%d %H:00',ts) AS utc_hour, version, count(*) AS requests,
       round(100.0*avg(code >= 400), 2) AS error_percent, sum(n) AS points
FROM requests GROUP BY utc_hour, version ORDER BY utc_hour, version;

SELECT version, CASE WHEN mean_position_m < -0.1 THEN 'negative'
                     WHEN mean_position_m <= 0.1 THEN 'near-zero' ELSE 'positive' END AS displacement,
       count(*) AS request_count
FROM requests WHERE code = 200 AND mean_position_m IS NOT NULL
GROUP BY version, displacement ORDER BY version, displacement;
