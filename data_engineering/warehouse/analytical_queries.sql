-- Analytical SQL Queries powering the Data Insights Dashboard (Section 14)

-- Q1: Apparent magnitude distribution of catalogued stars
-- name: magnitude_distribution
SELECT
    CASE
        WHEN apparent_mag < 0 THEN '< 0 (Brilliant)'
        WHEN apparent_mag < 2 THEN '0 - 2 (Bright)'
        WHEN apparent_mag < 4 THEN '2 - 4 (Moderate)'
        WHEN apparent_mag < 6 THEN '4 - 6 (Naked-Eye Limit)'
        ELSE '6+ (Telescopic)'
    END AS mag_bin,
    COUNT(*) AS star_count
FROM dim_star
WHERE apparent_mag IS NOT NULL
GROUP BY mag_bin
ORDER BY MIN(apparent_mag);

-- Q2: Stellar distance distribution (parsecs)
-- name: distance_distribution
SELECT
    CASE
        WHEN distance_pc < 10 THEN '0 - 10 pc'
        WHEN distance_pc < 50 THEN '10 - 50 pc'
        WHEN distance_pc < 150 THEN '50 - 150 pc'
        WHEN distance_pc < 500 THEN '150 - 500 pc'
        ELSE '500+ pc'
    END AS distance_bin,
    COUNT(*) AS star_count
FROM dim_star
WHERE distance_pc IS NOT NULL AND distance_pc > 0
GROUP BY distance_bin
ORDER BY MIN(distance_pc);

-- Q3: Spectral classification breakdown
-- name: spectral_distribution
SELECT
    COALESCE(spectral_class, 'Unclassified') AS spectral_class,
    COUNT(*) AS star_count
FROM dim_star
GROUP BY COALESCE(spectral_class, 'Unclassified')
ORDER BY star_count DESC;

-- Q4: Records per catalogue
-- name: catalogue_counts
SELECT
    c.catalogue_code,
    c.catalogue_name,
    COUNT(m.measurement_id) AS measurement_count
FROM dim_catalogue c
LEFT JOIN fact_star_measurements m ON c.catalogue_id = m.catalogue_id
GROUP BY c.catalogue_code, c.catalogue_name
ORDER BY measurement_count DESC;

-- Q5: Duplicate records detected across pipeline runs
-- name: duplicate_summary
SELECT
    catalogue_code,
    SUM(duplicate_records) AS total_duplicates_detected,
    SUM(rejected_records) AS total_rejected_records
FROM fact_data_quality
GROUP BY catalogue_code;

-- Q6 & Q9: Identification attempts and success rate
-- name: identification_summary
SELECT
    COUNT(*) AS total_attempts,
    SUM(CASE WHEN success THEN 1 ELSE 0 END) AS successful_attempts,
    AVG(image_quality_score) AS avg_quality_score,
    AVG(constellation_match_confidence) AS avg_match_confidence
FROM fact_identification_results;

-- Q7: Most frequent image-quality problems
-- name: quality_issues
SELECT
    COALESCE(primary_quality_issue, 'none') AS issue,
    COUNT(*) AS occurrence_count
FROM fact_identification_results
WHERE primary_quality_issue IS NOT NULL
GROUP BY primary_quality_issue
ORDER BY occurrence_count DESC;

-- Q8: Most frequently identified constellations
-- name: top_constellations
SELECT
    identified_constellation_iau AS iau_code,
    COUNT(*) AS observation_count
FROM fact_identification_results
WHERE identified_constellation_iau IS NOT NULL
GROUP BY identified_constellation_iau
ORDER BY observation_count DESC;

-- Q10: Pipeline processing duration trend
-- name: pipeline_duration_trend
SELECT
    run_id,
    pipeline_name,
    catalogue_code,
    layer,
    status,
    duration_seconds,
    records_transformed,
    started_at
FROM fact_pipeline_runs
ORDER BY started_at DESC
LIMIT 50;
