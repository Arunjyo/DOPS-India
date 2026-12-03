# Assets Folder

Place the following files here:

## Logo & Branding
- `logo.png` — System logo (recommended: 200x60px, transparent background)
- `favicon.ico` — Browser favicon (32x32px)
- `logo-white.png` — White version for dark backgrounds

## Sample Data Files (DOPS India)
- `sample_malaria_data.csv` — Malaria sample data (56 weeks across 12 Indian states)
- `sample_cholera_data.csv` — Cholera sample data (56 weeks across 12 Indian states)
- `sample_dengue_data.csv` — Dengue sample data (56 weeks across 12 Indian states)
- `sample_chikungunya_data.csv` — Chikungunya sample data (56 weeks across 12 Indian states)
- `sample_typhoid_data.csv` — Typhoid sample data (56 weeks across 12 Indian states)

Required columns:
`report_date, state_code, case_count, death_count, avg_temp, rainfall_mm, humidity`
Optional columns: `hospitalized_count, source`

## Sample CSV Format
```
report_date,state_code,case_count,death_count,avg_temp,rainfall_mm,humidity,hospitalized_count,source
2025-01-06,MH,168,2,26.1,12.4,50.2,20,IDSP
2025-01-13,KA,145,2,25.4,15.0,52.8,17,IDSP
2025-01-20,TN,139,1,27.8,18.3,55.1,16,IDSP
2025-01-27,KL,184,2,26.9,28.5,64.0,22,IDSP
```

## Icons
- Place any custom SVG icons here
- Font Awesome 6 is loaded via CDN (no files needed)
