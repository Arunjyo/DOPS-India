-- Disease Outbreak Prediction System (DOPS India) - MySQL Seed Data
-- For XAMPP / MariaDB: mysql -u root -p disease_outbreak_db < seed.sql

-- Diseases (Malaria, Cholera, Dengue, Chikungunya, Typhoid)
INSERT IGNORE INTO diseases (id, name, transmission_type, incubation_days, description) VALUES
(1, 'Malaria', 'Vector-borne (Anopheles mosquito)', 10, 'Parasitic disease caused by Plasmodium species'),
(2, 'Cholera', 'Waterborne (Vibrio cholerae)', 2, 'Acute diarrheal infection caused by ingestion of contaminated water/food'),
(3, 'Dengue', 'Vector-borne (Aedes aegypti mosquito)', 5, 'Viral illness transmitted by Aedes mosquitoes, peaking during monsoon and post-monsoon periods'),
(4, 'Chikungunya', 'Vector-borne (Aedes mosquito)', 4, 'Viral disease transmitted by Aedes mosquitoes causing acute fever and severe joint pain'),
(5, 'Typhoid', 'Waterborne / Foodborne (Salmonella Typhi)', 10, 'Systemic bacterial infection spread through contaminated water and food');

-- India States and Union Territories (36 total, ISO 3166-2:IN codes)
INSERT IGNORE INTO locations (state_code, state_name, district_name, latitude, longitude, population) VALUES
('AN', 'Andaman and Nicobar Islands', NULL, 11.7401, 92.6586, 403000),
('AP', 'Andhra Pradesh', NULL, 15.9129, 79.7400, 53903000),
('AR', 'Arunachal Pradesh', NULL, 28.2180, 94.7278, 1570000),
('AS', 'Assam', NULL, 26.2006, 92.9376, 35607000),
('BR', 'Bihar', NULL, 25.0961, 85.3131, 124799000),
('CH', 'Chandigarh', NULL, 30.7333, 76.7794, 1179000),
('CT', 'Chhattisgarh', NULL, 21.2787, 81.8661, 29436000),
('DH', 'Dadra and Nagar Haveli and Daman and Diu', NULL, 20.1809, 73.0169, 959000),
('DL', 'Delhi', NULL, 28.7041, 77.1025, 19814000),
('GA', 'Goa', NULL, 15.2993, 74.1240, 1586000),
('GJ', 'Gujarat', NULL, 22.2587, 71.1924, 63872000),
('HP', 'Himachal Pradesh', NULL, 31.1048, 77.1734, 7451000),
('HR', 'Haryana', NULL, 29.0588, 76.0856, 28204000),
('JH', 'Jharkhand', NULL, 23.6102, 85.2799, 38593000),
('JK', 'Jammu and Kashmir', NULL, 33.7782, 76.5762, 13606000),
('KA', 'Karnataka', NULL, 15.3173, 75.7139, 67562000),
('KL', 'Kerala', NULL, 10.8505, 76.2711, 35699000),
('LA', 'Ladakh', NULL, 34.1526, 77.5771, 289000),
('LD', 'Lakshadweep', NULL, 10.5667, 72.6417, 68000),
('MH', 'Maharashtra', NULL, 19.7515, 75.7139, 123144000),
('ML', 'Meghalaya', NULL, 25.4670, 91.3662, 3366000),
('MN', 'Manipur', NULL, 24.6637, 93.9063, 3091000),
('MP', 'Madhya Pradesh', NULL, 22.9734, 78.6569, 85358000),
('MZ', 'Mizoram', NULL, 23.1645, 92.9376, 1239000),
('NL', 'Nagaland', NULL, 26.1584, 94.5624, 2249000),
('OD', 'Odisha', NULL, 20.9517, 85.0985, 46356000),
('PB', 'Punjab', NULL, 31.1471, 75.3412, 30141000),
('PY', 'Puducherry', NULL, 11.9416, 79.8083, 1504000),
('RJ', 'Rajasthan', NULL, 27.0238, 74.2179, 81032000),
('SK', 'Sikkim', NULL, 27.5330, 88.5122, 690000),
('TG', 'Telangana', NULL, 18.1124, 79.0193, 39362000),
('TN', 'Tamil Nadu', NULL, 11.1271, 78.6569, 77841000),
('TR', 'Tripura', NULL, 23.9408, 91.9882, 4169000),
('UP', 'Uttar Pradesh', NULL, 26.8467, 80.9462, 237882000),
('UT', 'Uttarakhand', NULL, 30.0668, 79.0193, 11250000),
('WB', 'West Bengal', NULL, 22.9868, 87.8550, 99609000);

-- Default users (password for all accounts: Admin@1234)
INSERT IGNORE INTO users (username, email, password_hash, role, organization, is_active) VALUES
('admin', 'admin@diseaseoutbreak.in', '$2b$12$g/QiIawYtU4rsoVbq1JZieRQ3K0sP1oDZYqcIBvOAkOqS8gnhce1W', 'admin', 'NCDC India (IDSP)', 1),
('epidemiologist1', 'epi1@diseaseoutbreak.in', '$2b$12$g/QiIawYtU4rsoVbq1JZieRQ3K0sP1oDZYqcIBvOAkOqS8gnhce1W', 'epidemiologist', 'Maharashtra State Health Dept', 1),
('viewer1', 'viewer1@diseaseoutbreak.in', '$2b$12$g/QiIawYtU4rsoVbq1JZieRQ3K0sP1oDZYqcIBvOAkOqS8gnhce1W', 'viewer', 'WHO India', 1);

-- Alert thresholds for each disease
INSERT IGNORE INTO alert_thresholds (disease_id, low_threshold, medium_threshold, high_threshold, critical_threshold)
SELECT id, 0.25, 0.50, 0.75, 0.90 FROM diseases;

-- Sample weekly case surveillance + weather data (56 weeks across 6 Indian states)
DROP PROCEDURE IF EXISTS seed_surveillance_india;
DELIMITER $$
CREATE PROCEDURE seed_surveillance_india()
BEGIN
    DECLARE malaria_id INT;
    DECLARE cholera_id INT;
    DECLARE dengue_id INT;
    DECLARE chik_id INT;
    DECLARE typh_id INT;
    DECLARE loc_id INT;
    DECLARE s_idx INT DEFAULT 1;
    DECLARE i INT;
    DECLARE dt DATETIME;
    DECLARE temp_val FLOAT;
    DECLARE rain_val FLOAT;
    DECLARE hum_val FLOAT;
    DECLARE monsoon_factor FLOAT;
    DECLARE base_m INT;
    DECLARE base_c INT;
    DECLARE base_d INT;
    DECLARE base_ch INT;
    DECLARE base_ty INT;

    SELECT id INTO malaria_id FROM diseases WHERE name = 'Malaria';
    SELECT id INTO cholera_id FROM diseases WHERE name = 'Cholera';
    SELECT id INTO dengue_id FROM diseases WHERE name = 'Dengue';
    SELECT id INTO chik_id FROM diseases WHERE name = 'Chikungunya';
    SELECT id INTO typh_id FROM diseases WHERE name = 'Typhoid';

    WHILE s_idx <= 6 DO
        IF s_idx = 1 THEN SELECT id INTO loc_id FROM locations WHERE state_code = 'MH';
        ELSEIF s_idx = 2 THEN SELECT id INTO loc_id FROM locations WHERE state_code = 'KA';
        ELSEIF s_idx = 3 THEN SELECT id INTO loc_id FROM locations WHERE state_code = 'TN';
        ELSEIF s_idx = 4 THEN SELECT id INTO loc_id FROM locations WHERE state_code = 'KL';
        ELSEIF s_idx = 5 THEN SELECT id INTO loc_id FROM locations WHERE state_code = 'DL';
        ELSE SELECT id INTO loc_id FROM locations WHERE state_code = 'OD';
        END IF;

        SET i = 56;
        WHILE i >= 1 DO
            SET dt = CAST(DATE_SUB(CURDATE(), INTERVAL (i * 7) DAY) AS DATETIME);
            -- Monsoon peak around weeks 20-38 of the year
            SET monsoon_factor = GREATEST(0.0, SIN((WEEK(dt, 1) - 18) * 3.14159 / 22.0));
            SET temp_val = ROUND(24.0 + 7.0 * COS((WEEK(dt, 1) - 20) * 3.14159 / 26.0) + (RAND() * 2.5), 1);
            SET rain_val = ROUND(10.0 + (220.0 * monsoon_factor) + (RAND() * 35.0), 1);
            SET hum_val  = ROUND(48.0 + (36.0 * monsoon_factor) + (RAND() * 8.0), 1);

            INSERT INTO environmental_data (location_id, measurement_date, temperature, rainfall, humidity, wind_speed)
            VALUES (loc_id, dt, temp_val, rain_val, hum_val, ROUND(6.0 + RAND() * 12.0, 1));

            SET base_m  = 110 + (s_idx * 18) + FLOOR(90 * monsoon_factor) + FLOOR(RAND() * 25);
            SET base_c  = 25  + (s_idx * 6)  + FLOOR(55 * monsoon_factor) + FLOOR(RAND() * 15);
            SET base_d  = 60  + (s_idx * 12) + FLOOR(130 * monsoon_factor) + FLOOR(RAND() * 25);
            SET base_ch = 35  + (s_idx * 9)  + FLOOR(85 * monsoon_factor) + FLOOR(RAND() * 20);
            SET base_ty = 45  + (s_idx * 10) + FLOOR(70 * monsoon_factor) + FLOOR(RAND() * 18);

            INSERT INTO case_surveillance (disease_id, location_id, report_date, case_count, death_count, hospitalized_count, source)
            VALUES (malaria_id, loc_id, dt, base_m, GREATEST(0, FLOOR(base_m * 0.012)), FLOOR(base_m * 0.12), 'IDSP');

            INSERT INTO case_surveillance (disease_id, location_id, report_date, case_count, death_count, hospitalized_count, source)
            VALUES (cholera_id, loc_id, dt, base_c, GREATEST(0, FLOOR(base_c * 0.025)), FLOOR(base_c * 0.22), 'IDSP');

            INSERT INTO case_surveillance (disease_id, location_id, report_date, case_count, death_count, hospitalized_count, source)
            VALUES (dengue_id, loc_id, dt, base_d, GREATEST(0, FLOOR(base_d * 0.015)), FLOOR(base_d * 0.18), 'IDSP');

            INSERT INTO case_surveillance (disease_id, location_id, report_date, case_count, death_count, hospitalized_count, source)
            VALUES (chik_id, loc_id, dt, base_ch, GREATEST(0, FLOOR(base_ch * 0.004)), FLOOR(base_ch * 0.10), 'IDSP');

            INSERT INTO case_surveillance (disease_id, location_id, report_date, case_count, death_count, hospitalized_count, source)
            VALUES (typh_id, loc_id, dt, base_ty, GREATEST(0, FLOOR(base_ty * 0.010)), FLOOR(base_ty * 0.16), 'IDSP');

            SET i = i - 1;
        END WHILE;
        SET s_idx = s_idx + 1;
    END WHILE;
END$$
DELIMITER ;

CALL seed_surveillance_india();
DROP PROCEDURE IF EXISTS seed_surveillance_india;
