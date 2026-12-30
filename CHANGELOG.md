# Changelog

All notable changes to the Eyrie sample management system will be documented in this file.

## [Unreleased]

### Added
 - Tests for every page, run with the Flask test client against a throwaway MongoDB given by `EYRIE_TEST_MONGO_URI`

### Fixed
 - Fixed `PUT /api/seqruns/{seqrun_id}` letting accounts with the `user` role overwrite sequencing run data
 - Fixed a request with a non-finite number (`NaN`) failing with a 500 instead of a 422
 - Fixed pages accepting a login cookie without checking its signature
 - Fixed the classification page of a sample that doesn't exist giving a 500
 - Fixed trends of the last days (`time_range` other than `all`) failing with a 500

### Changed
 - Flagging a contaminant across a sequencing run needs the admin or uploader role and a POST, `POST /api/seqruns/{seqrun_id}/flag-contamination` with `species_name` in the JSON body, instead of a GET that any link could trigger
 - Pages say that the database can't be reached, with a 503, while MongoDB is down
 - `eyrie-cli` 1.0.0 replaces `eyrie-popup`, whose last version is 0.5.0. `popup upload` and `popup test-connection` are now `eyrie-cli upload` and `eyrie-cli test-connection`, using `http://localhost:3000/api` unless `--api` is given. There is no `generate-config`, since TRANA writes the YAML itself. YAML files made by eyrie-popup still work
 - `eyrie-cli upload` warns about analysis files in the YAML that it can't find, instead of leaving them out silently
 - `eyrie-cli` is only published to Docker Hub, not to PyPI, which refuses packages that depend on emuse from GitHub
 - Eyrie runs as one Flask app in one container and image, `clinicalgenomicslund/eyrie`, instead of `eyrie-backend` (FastAPI) and `eyrie-frontend`. The API keeps its paths, methods, status codes and JSON under `/api` (and `EXTERNAL_BASE_PATH/api`), so eyrie-popup and other clients need no changes. Apache needs a single `ProxyPass /eyrie`. The old images are no longer updated
 - The API accepts the pages' login cookie as well as `Authorization: Bearer`, so the pages' JavaScript calls it on the same site
 - The image runs gunicorn with 2 worker processes of 8 threads; set `WEB_CONCURRENCY` to change the number of workers
 - Removed environment variables: `INTERNAL_BACKEND_URL`, `EXTERNAL_API_URL`, `BACKEND_BASE_PATH`, `BACKEND_HOST_PORT`, `FRONTEND_HOST_PORT` (replaced by `EYRIE_HOST_PORT`), `FRONTEND_VERSION` and `BACKEND_VERSION`
 - Removed the automatic API documentation at `/docs`, the web app's unused `/api/...` routes that passed requests on to the backend, and `run-dev.py`
 - Pages read and change data with the same functions as the API, instead of calling it over HTTP. They check that the account is still active on every page, as the API does, and show the reason when saving a user or a setting fails
 - Removed `requests` as a dependency, and `run-local.py` and `requirements-local.txt`, an old in-memory server unrelated to Eyrie as it is now
 - The database layer uses PyMongo's synchronous client instead of the async one, and its modules lose their `async_` prefix
 - MongoDB refuses a second sample, sequencing run or user with the same ID, with unique indexes created at the first request, and species flags changed by several people at once are all kept

## [0.6.3]

### Fixed
 - Fixed logged-in users being able to open files outside the analysis files directory, and page source files being served without login
 - Fixed the login page and the link back from a sample following addresses outside Eyrie

## [0.6.2]

### Fixed
 - Fixed the samples tables showing no samples when one of them was uploaded without metadata, as `popup upload` does without `--sample-metadata`

## [0.6.1]

### Fixed
 - Fixed `GET /api/sample/{sample_id}`, `GET /api/sample/{sample_id}/negative-controls` and `GET /api/trends/data` not requiring login
 - Fixed `GET /api/system/debug`, which shows part of the MongoDB address, not requiring an admin login
 - Fixed analysis files being served to anyone with a made-up login cookie; the backend now checks the login first
 - Fixed login tokens being written to the frontend log when a sequencing run was opened

## [0.6.0]

### Added
 - Added the installed emuse version to the run's Spike Settings card, with a warning when it differs from the version the run's settings were kept with (`classification_settings.installed_emuse_version` in `GET /api/seqruns/{seqrun_id}`)

### Fixed
 - Fixed the backend failing until it was restarted when its first requests arrived at the same time or before MongoDB was up, which also left old comments unconverted
 - Fixed QC and general comments failing on samples created with `POST /api/samples`
 - Fixed setting the category of a sample uploaded without metadata
 - Fixed the run QC overview, read quality and trends failing on samples without metadata, read statistics or abundances
 - Fixed one failing sample stopping Manage Samples from setting QC or category for the rest; the samples it failed for are listed
 - Fixed passed or failed samples keeping their QC status when a negative control in their run was uploaded, re-uploaded or had its metadata changed, or when the run's current settings were applied, even though their negative control comparison changed. QC goes back to unprocessed on the samples whose comparison changed, with a QC comment saying why; others keep their status. The sample upload, `PATCH` and apply responses list them in `comparison_qc_resets`

### Changed
 - Reorganised the sample overview: a header with the sample's identity, QC status, QC by and actions, then Comments next to Krona, sample details next to classification and read statistics before and after trimming, and the read quality vs length plots before and after trimming side by side. Empty metadata rows are hidden
 - Merged QC and general comments into one Comments timeline, with each comment marked as QC or general. General comments are now added like QC comments, with who wrote them and when, instead of one text that gets overwritten. Existing comments are converted when the backend starts, and uploads in the old shape are still accepted

## [0.5.0]

### Added
 - Added sample `category` metadata (`production`, `validation` or `test`) to eyrie-popup and the samples table
 - Added `lims_id` to the eyrie-popup sample metadata file, so LIMS IDs can be uploaded or updated
 - Added LIMS ID and run date (from the sequencing run ID) columns to the samples table
 - Added reads, percentage filtered and mean read quality after filtering to the samples table, with cells shaded by configurable QC boundaries
 - Added Manage Samples menu to the samples tables: export to LIMS as TSV (QC status, top hits and contaminants, with `lims_id`, `sample_id` or `sample_name` as ID), set QC and update category (admin only)
 - Added admin-only `PUT /api/sample/{sample_id}/category`
 - Added `view=table` and `sequencing_run_id` parameters to `GET /api/samples`, so the samples tables only load the fields they show
 - Added a filter bar to the samples tables: search, sequencing run, sample type, material, QC status, categories, and minimum reads, quality and percentage filtered
 - Added a category filter to trends
 - Added a filter bar to the sequencing runs table: search, pipeline status, spikes detected, minimum samples and run date range
 - Added the Eyrie bird logo next to the Eyrie name in the navbar and on the login page, and as the browser tab and home-screen icon
 - Changed the navbars from black to a pale green that suits the logo, with the current page's button in the same sage green
 - Changed the species abundance table to the samples table layout: select species with checkboxes and mark them as top hits or contaminants, or clear their flags, from a Manage Classification menu; top hit rows are green, contaminants red and the spike species blue, with a key under the table
 - Changed the samples, users and species abundance tables to select rows with a checkbox in the header row instead of Select All and Clear Selection buttons, and named every table in its header with an info tooltip
 - Added emuse v1.3.0 (kclinmicro/emuse, installed from its git tag) to eyrie-popup and the backend for read assignment and summary statistics and negative control comparison
 - Added read assignment probabilities and lineage to uploaded taxonomic hits
 - Added `classification_qc` summary stats (reads before and after filtering, read length/quality) to uploaded samples
 - Added `--rel-abundance-file` and `--read-assignment-file` options to `popup generate-config`
 - Added spike species settings with admin endpoints `GET`/`PUT /api/admin/settings/spike-species`, plus `POST .../add`, `POST .../remove` and `PUT .../normaliser`, which change one setting without overwriting other changes
 - Added `GET /api/sample/{sample_id}/classification` that flags taxonomic hits against the run's negative controls and spike species using emuse
 - Added a Spike Species admin tab: add or remove spike species and set or clear the normalising species from a Manage Spike Species menu
 - Added spike, negative control and low abundance highlighting to the classification view
 - Added a read assignment probability (Prob) column and a sequencing summary with reads before and after filtering to the classification view
 - Added a warning on the classification view when the negative control comparison could not be loaded, and a note naming negative controls left out because they have no taxonomic results
 - Added `excluded_controls` and `normaliser` (the normaliser used for the sample, or none) to `GET /api/sample/{sample_id}/classification`
 - Added a note and a per-species marker on the classification view when enrichment could not be checked because no normaliser is set, or the sample or a negative control has no normalising spike, plus `controls_without_normaliser` and per-hit `enrichment_unchecked_against` in `GET /api/sample/{sample_id}/classification`
 - Added backend and eyrie-popup tests for negative control comparison, spike settings and Emu file handling, run by a Tests GitHub Actions workflow on pull requests and pushes to master
 - Added spike settings per sequencing run: each run keeps the spike species, normaliser, thresholds and emuse version it had when its first sample was uploaded, and the Admin spike species are the defaults for new runs
 - Added the enrichment and low abundance thresholds to the Admin spike settings (`PUT /api/admin/settings/spike-species/thresholds`), used for new sequencing runs
 - Added a Spike Settings card to the run Information tab, where admins can apply the current settings to the run; who applied them, when and the replaced settings are recorded
 - Added `POST /api/seqruns/{seqrun_id}/classification-settings/apply` (admin only), and `classification_settings` to `GET /api/seqruns/{seqrun_id}`
 - Added `reset_review` to `PUT /api/sample/{sample_id}`, and `qc_reset` to its response
 - Added the run's spike settings to the classification view legend, and a note listing flagged species that are not in the current results
 - Added a Clear selected button to that note, so flags on species no longer in the results can be removed
 - Added `obsolete_flag_samples` to the sequencing run statistics, and a note on the run's Quality Control tab and the sequencing runs table when samples have flags on species no longer in the results
 - Added a full name to users, set on the admin create and edit user pages and shown in the users table
 - Added `qc_history` and `species_flag_history` to samples, recording who set each QC status and who added or removed each species flag, and when, including QC and flag changes from re-uploads, which are marked with `reason: re-upload`
 - Added a QC By column to the samples table and a Flagged By column to the species abundance table, showing initials from the full name (or the username without one), with the full name and date on hover; QC By is empty after a re-upload resets QC
 - Added `reviewed_by` and `reviewed_at` columns to the LIMS export, with who set the QC status and each flag and the full timestamp, or `unknown` for reviews made before reviewers were recorded; top hits and contaminants are exported one species per row

### Fixed
 - Fixed `PATCH /api/sample/{sample_id}` changing QC, comments, flags or results without recording who changed them or resetting QC; it now accepts only the sample name, LIMS ID, classification, pipeline software and metadata, and rejects other fields
 - Fixed True Hits counting samples whose only top hits are no longer in their results
 - Fixed the samples table and LIMS export listing top hits and contaminants that are no longer in the sample's results
 - Fixed negative control tables on the classification view showing only the 10 most abundant species, which hid low-abundance contaminants
 - Fixed the 4th and 5th columns of every table being hidden on small screens
 - Fixed table action menus opening behind the table header row
 - Fixed the web interface hanging for up to 30 seconds, e.g. when clearing species flags: the frontend ran a single synchronous gunicorn worker that idle browser connections could block; it now uses threaded workers
 - Fixed trends showing no data for runs without an uploaded run report, by falling back to the date in the run ID; samples that still have no date are counted in the chart header
 - Fixed `pipeline_software` not being sent when uploading samples
 - Fixed `PUT /api/sample/{sample_id}/species-flags` not requiring login
 - Fixed analysis files being served without login
 - Fixed eyrie-popup Docker image build by installing git
 - Fixed negative controls after the 12th in a sequencing run being left out
 - Fixed negative controls without uploaded taxonomic results being compared as controls with no species, which flagged every species as not in negative controls
 - Fixed a sample's normalising spike at 0% abundance flagging species as enriched
 - Fixed samples being compared with negative controls of the other classification type (16S or ITS)
 - Fixed a negative control being listed among its own negative controls on the classification view
 - Fixed the detected spike species depending on hit order; the most abundant spike species is used
 - Fixed `PUT /api/admin/settings/spike-species` accepting blank names or the same species twice in different case, and removing spike species or setting the normaliser depending on case
 - Fixed `popup generate-config` taking the first of several matching rel-abundance files, or another sample's file with the same prefix; it now stops and asks for `--rel-abundance-file`
 - Fixed `popup generate-config` taking the read assignment file from a different Emu run than the rel-abundance file
 - Fixed eyrie-popup uploading a sample with no species when its rel-abundance file was missing, ambiguous or unreadable; the upload now fails
 - Fixed eyrie-popup uploading a sample with no species when its rel-abundance file was empty, had only a header or lacked the `tax_id`, `abundance` or `species` column, and accepting malformed rows; the upload now fails and names the line
 - Fixed contamination analysis, positive control validation, flagging a contaminant across a run and the contaminant abundance trend failing on samples without taxonomic results; the trend leaves these samples out of its average
 - Fixed negative controls uploaded with null hits being compared as controls with no species
 - Fixed `popup upload` exiting with status 0 when an upload failed or its arguments were invalid; it now exits with status 1
 - Fixed `popup test-connection` exiting with status 0 when the connection or authentication failed; it now exits with status 1
 - Fixed an unreadable read assignment or MultiQC file stopping a sample upload; those metrics are skipped with a warning
 - Fixed re-uploading a sample resetting its QC status, comments, top hit and contaminant flags, metadata and LIMS ID; a re-upload now replaces only the pipeline results and is noted in the sample's QC comments
 - Fixed re-uploading a sample removing its results, NanoPlot statistics or file links when the upload lacked them or sent them empty or in part; these are kept unless `--force` is used
 - Fixed re-uploading a sample keeping its QC status when its species or relative abundances changed; QC goes back to unprocessed and the QC comment says why. An identical re-upload keeps the QC status
 - Fixed `popup upload --sample-metadata --create-missing` sending an empty string as the new sample's comments
 - Fixed `PUT /api/sample/{sample_id}` returning 500 instead of 400 when the sample IDs differ

### Changed
 - Changed `sample_type` to `clinical`, `negative control` or `positive control`
 - Changed the samples and sequencing run samples tables to one shared compact, bordered table without coloured badges, with frozen metadata columns and QC status shaded green/red
 - Changed top hits, contaminants and comments in the samples table to counts, listing them on hover, with comment counts linking to the sample
 - Changed the sample name to open the sample and the first column to a selection checkbox, with Select All and Clear Selection buttons
 - Changed the samples table header to show total, unreviewed, passed, failed and selected counts
 - Changed status badges in tables (users, pipeline tasks, positive controls, abundance) to coloured cells, and table header rows to dark grey-green
 - Changed buttons, badges, form fields and dialogs back to Bootstrap's standard styling (normal case, standard padding and borders), keeping square corners
 - Changed all data tables to the compact bordered style with dark grey-green, title-case, non-bold header rows without light borders
 - Removed the white outlines from the navbar buttons
 - Removed the sample count badge from the sequencing run tabs
 - Changed user management to the samples table layout: select users with checkboxes and update their role or status, activate, deactivate or delete them from a Manage Users menu (your own account is always skipped), with the username opening the edit page
 - Changed the trends filters to a one-line bar like the samples filter, with Export Chart in the chart header
 - Changed card headers to a sage green from the logo, except on the sample pages where they are grouped by content: information light blue, QC and comments yellow, summaries, data and plots green
 - Changed Bootstrap's blue (buttons, links, checkboxes, focus outlines, selected menu items and progress bars) to the logo greens
 - Changed the sample overview and NanoPlot statistics tables to the compact table style, with low values shown as red cells
 - Changed the NanoPlot page to the sample page colours: neutral view icons, the selected view in pale blue, and NanoStats Comparison as a compact Unprocessed/Processed table
 - Changed the sequencing runs table to the compact layout, with the run ID opening the run, a run date column and spikes detected shaded green/amber/red by the share of samples missing a spike
 - eyrie-popup requires Python 3.11 or later
 - `popup generate-config` finds Emu files for any TRANA preprocessing, not only a `{sample_id}*` glob
 - Removed spike detection from eyrie-popup, spike species are configured in Eyrie
 - Spike species on the sample, sample list and sequencing run pages are found from the admin spike species settings, ignoring case
 - Changed the admin area to Users and Spike Species tabs; Admin opens Users, and adding or editing a user stays under the Users tab
 - The backend requires pydantic 2
 - eyrie-popup sends no taxonomic data for samples uploaded without results, so they are not used as negative controls
 - `popup upload --force` resets the QC status, comments and flags of a re-uploaded sample and removes results not in the upload, instead of allowing an upload over existing comments
 - eyrie-popup updates sample metadata with `PATCH /api/sample/{sample_id}` instead of re-sending the whole sample

## [0.4.1]

### Added

### Fixed
 - Fixed backend Docker image build failing in the release workflow — switched backend and frontend base images to `python:3.11.13-bullseye` and removed the `apt-get upgrade` step (gcc and curl ship with the base image)
 - Fixed invalid `docker/build-push-action@v6.8` reference in the eyrie-popup Docker Hub workflow

### Changed
 - Updated GitHub Actions in the release workflow to current versions and added manual `workflow_dispatch` trigger
 - Documented the eyrie-popup tag-based release process in its README

## [0.4.0]

### Added
 - Added negative controls display in classification view with automatic detection from same sequencing run
 - Added MongoDB query to find negative controls by sequencing_run_id and metadata.sample_type 'negative control'
 - Added backend API endpoint `/api/sample/{sample_id}/negative-controls` to retrieve negative control data
 - Added frontend integration to display up to 4 negative control tables side-by-side below main classification data
 - Added negative control tables showing Species, Abundance %, and Estimated Counts (excluding flag columns)
 - Added favicon.ico support to both base.html and sample_base.html templates for consistent branding
 - Implemented QC (array with timestamps/users) and general (string) comments with separate submission buttons
 - Added display sample metadata fields (sample_type, material, dilution, etc.)
 - Added ability to upload sample metadata via eyrie-popup tool
 - Added `/api/system/health` endpoint for proper application health checking
 - Added comprehensive version display across all pages including login page footer, navbar brand, user dropdown, and global footer
 - Added new trends metrics: library concentration, multiple finds rate, sample count, and Sanger match rate
 - Added proportion analysis, chart types, and genus-level filtering to trends
 - Added dominant species & `sequencing_run_id` category and abundance percentage metric for species composition analysis
 - Added chart type selection: line, bar, and stacked area charts for different visualization needs
 - Added dilution, genus filter for advanced species analysis
 - Standardized spike concentration filter field with predefined values: IC3/IC4
 - Standardized sample type filter with predefined values: validation, patient, negative control, positive control
 - Standardized dilution filter with laboratory standard values: 1:1, 1:10
 - Added GA workflows to publish eyrie-popup to PyPI and dockerhub on tag push
 - Added sequencing runs table view with statistics (total samples, approved, true hits, spikes detected)
 - Added individual sequencing run pages with tabbed interface (samples and information tabs)
 - Added filtered samples view for each sequencing run showing only samples from that run
 - Added context-aware back navigation that stores user's origin page when viewing samples (return sequencing run or samples)
 - Added pipeline file discovery and serving for sequencing run information display
 - Added structured pipeline data parsing and storage (parameters JSON, execution trace TSV, software versions YAML)
 - Added Pipeline Files interface with server-side rendering for structured data display as interactive tables
 - Added `EYRIE_ANALYSIS_FILES_PATH` environment variable for configurable analysis file paths
 - Added standardized analysis path construction using `get_analysis_path()` function for both samples and seqruns
 - Added full sequencing run metadata parsing from .md report files (generated by Nanopore) with JSON extraction in eyrie-popup
 - Added sequencing run metadata fields to seqruns collection (device_id, flow_cell_id, exp_start_time, etc.)
 - Added sequencing run metadata display to frontend seqrun information pages
 - Added seqrun QC panel containing negatice control analysis, positive control analysis, read quality anlysis, taxonomic diversity analysis, and outlier detection
 - Added negative control column to seqrun contamination analysis table
 - Added `--force`/`-f` flag to eyrie-popup `upload` command to bypass the comment guard
 - Added low read count warning in nanoplot view — read counts below 500 are highlighted in red
 - Added `read_count_class` Jinja2 template filter for conditional read count CSS styling
 - Added `procps` to `Dockerfile`

### Fixed
 - Fixed MongoDB connection issues by removing root authentication requirements
 - Fixed misleading success messages in eyrie-popup when uploads actually fail
 - Fixed trends page dynamic filter population by using proper `@api_authentication` decorator pattern
 - Fixed CSV delimiter detection in eyrie-popup to prevent periods in data values from being treated as field separators
 - Fixed warning when production app is not using `https://`
 - Fixed long values (e.g. sample_id) overflowing the General Information card in the sample view — text now wraps

### Changed
 - Reorganized three-column layout with metadata card and centered visualizations
 - Changed db to hierarchical organization (nested file paths)
 - Removed authentication barriers for direct database access without requiring `db.auth()`
 - Unified upload command in eyrie-popup supporting both sample data and metadata
 - Improved eyrie-popup upload command with accurate status messaging
 - Comprehensive removal of unnecessary comments across entire codebase
 - Updated Docker Compose configuration to support both pre-built images and local development builds
 - Changed Docker builds to python v11.3.0
 - Simplified branding from "Eyrie Sample Manager" to "Eyrie" across all user interfaces, API responses, and documentation
 - Enhanced trends analysis with metadata-based grouping and filtering capabilities
 - Changed `spike_species` to `spike_concentration` with IC3/IC4 validation in trends system
 - Migrated sequencing run date storage to MongoDB ISODate format for better performance
 - Simplified eyrie-popup directory structure by removing `run_directory` concept entirely
 - Changed `base_path` to `analysis_output_dirpath` for clearer naming and direct file path resolution
 - Updated generate-config command to use explicit flags (--analysis-output-dirpath, --sample-id) instead of positional arguments
 - Changed dirnames in `analysis-files/`
 - Sequencing run information pages now display comprehensive device, flow cell, and protocol metadata when available
 - Renamed `--metadata` option to `--sample-metadata` to distinguish from new sequencing run metadata functionality in eyrie-popup
 - Removed `sequencing_run_date` field from samples collection -> trends now uses `exp_start_time` from seqruns collection
 - Replaced lims id and sample id columns with sample type and material columns in sample tables
 - Simplified trends chart generation with reduced code complexity across backend and frontend
 - Moved analysis summary below detected contaminating species table in seqrun contamination analysis view
 - Replaced Flask-Login session authentication with JWT-only authentication using HTTP-only cookies
 - Added `JWT_COOKIE_SECURE` environment variable for production HTTPS configuration
 - eyrie-popup upload now cancels when re-uploading a sample that has existing comments in `comments.other` or `comments.qc` — use `--force`/`-f` to override
 - Changed default nanoplot view to summary statistics (was: length-quality scatter plot)
 - Simplified `library_concentration_class` filter — only flags red below 1 ng/µL, removed orange/yellow thresholds
 - Changed contamination analysis plot to display sample_name instead of sample_id on x-axis and hover text

## [0.3.0]

### Added
 - Added MIT license
 - README uses shields to fetch license and version number
 - Added `environment.prod` file with dual URL configuration for Apache reverse proxy
 - Added `apache-proxy.conf` with complete Apache proxy configuration
 - Created environment-based deployment system with version management
 - Added support for external vs internal URL routing
 - Configured host port mapping for production deployment
 - Created Flask authentication decorators (`@login_required`, `@admin_required_view`, `@role_required`)
 - Implemented server-side route protection that cannot be bypassed client-side
 - Added session-based authentication validation for all protected routes
 - Created centralized authentication decorator system in `auth/decorators.py`
 - Added comprehensive trends analysis with interactive Plotly charts
 - Implemented trends API endpoint with time-based filtering and grouping options
 - Added multiple metrics analysis for trends: read counts, quality scores, contaminants, top hits
 - Created dedicated trends blueprint with complete frontend implementation
 - Implemented Jinja template conditionals for admin button rendering
 - Admin buttons only exist in HTML for admin users (cannot be bypassed)
 - Switched from `send_file()` to `render_template()` for dynamic user context
 - Added `current_user` parameter to all templates for role-based rendering
 - Added `@api_authentication` decorator to all sample data endpoints
 - Protected trends API with authentication requirements
 - Added server-side validation to QC and comment update endpoints
 - Implemented comprehensive API endpoint protection
 - Added classification view with two-column flagging: green stars (top hits) and red flags (contaminants)
 - Added unified species flags API endpoint (`PUT /api/samples/{sample_id}/species-flags`) 
 - Added flags persistence in MongoDB with `flagged_contaminants` and `flagged_top_hits` fields
 - Added comprehensive flagging summary statistics display for both flag types
 - Added spike species configuration and detection functionality
 - Implemented end-to-end spike detection from parsing to frontend display
 - Added spike species highlighting in Species Abundance table with blue background
 - Added spike species display in Classification Summary cards
 - Added "Estimated Counts" column and CSV export functionality
 - Created reusable Jinja2 macros for consistent sample view rendering
 - Added dynamic navigation with shared navbar component
 - Converted database operations from synchronous PyMongo to async Motor driver
 - Implemented lazy database initialization for improved performance
 - Added async support throughout the backend API for better scalability
 - Added environment-aware URL construction to replace hardcoded base paths
 - Implemented dynamic URL generation system for subdirectory deployments
 - Added support for flexible base path configuration
 - Added multi-platform Docker build support for production deployment flexibility
 - Implemented explicit Docker networks for reliable service connectivity
 - Enhanced Docker configuration management and stability
 - Replaced hardcoded API version strings with dynamic imports from `__version__.py` files
 - Restructured eyrie-popup codebase into logical modules for improved maintainability
 - Added new trends endpoint with comprehensive filtering and grouping capabilities
 - Added version management for all Docker images including MongoDB

### Fixed
 - Fixed client-side admin button hiding that could be manipulated
 - Removed JavaScript-based authentication checks in favor of server-side protection
 - Fixed API endpoints missing authentication requirements
 - Fixed logout function across all views and corrected API endpoint calls
 - Fixed Docker container networking and API proxy routing
 - Fixed hardcoded API URLs to use relative paths
 - Removed debug print statements that exposed session data in frontend logs
 - Fixed eyrie-popup file path prepending logic to only use run_directory when provided
 - Resolved Apache compatibility issues by changing data file routes from `/data` to `/analysis-files`
 - Fixed HTML file serving and path mismatches between database and web serving
 - Fixed file formatting and removed deprecated functions

### Changed
 - Eliminated JavaScript-based security decisions that could be bypassed
 - Implemented robust session-based authentication with HTTP-only cookies
 - Enhanced API endpoint security with comprehensive authentication requirements
 - Improved navbar layout and responsive design
 - Enhanced table layouts and Krona plot responsiveness
 - Disabled automatic chart updates in favor of manual updates
 - Converted frontend to API proxy architecture for improved service communication
 - Replaced JavaScript table rendering with server-side Flask/Jinja template rendering
 - Implemented server-side template rendering for better performance and security
 - Removed unused JavaScript files and components
 - Replaced client-side authentication with server-side Flask decorators
 - Removed template inheritance attempt in favor of standalone templates with user context
 - Changed all sample API endpoints to require authentication
 - Modified species flagging endpoints to use session-based authentication for frontend compatibility
 - Changed from static file serving to dynamic Jinja template rendering
 - Admin buttons conditionally rendered based on server-side user role
 - User context passed to all templates for role-based UI decisions
 - Created shared JavaScript directory and reorganized utilities
 - Migrated frontend to API proxy architecture pattern
 - Restructured sample view routing with unified navigation system
 - Removed standalone classification and nanoplot blueprints in favor of integrated sample views
 - Changed data file mount paths from /data to /analysis-files for Apache security compatibility
 - Updated Docker volumes and Flask functions to use consistent /analysis-files naming
 - Switched data file serving from direct static access to authenticated endpoint routing
 - Updated `docker-compose.yml` to use environment variables with fallback defaults
 - Configured dual URL system for Apache proxy deployment
 - Updated README with production deployment instructions
 - Enhanced environment configuration system and Docker setup
 - Enhanced file path handling and upload parsing flexibility
 - Moved authenticated data file serving to proper blueprint with authentication decorators

## [0.2.1]

### Added

### Fixed

 - Fixed `.gitignore` *auth* bug

### Changed

## [0.2.0]

### Added
 - Added persistent contamination flagging functionality for taxonomic species
 - Implemented contamination flags API endpoint (`PUT /api/samples/{sample_id}/contamination`)
 - Added contamination flags persistence in MongoDB with `flagged_contaminants` field
 - Added interactive flag buttons for each species
 - Added contamination summary statistics display (flagged contaminants count)
 - Implemented three-tab navigation system: Overview, Classification, and Nanoplot views
 - Added view-specific data loading and display functionality
 - Added display of all 8 processed NanoStats metrics
 - Added proper number formatting and unit display
 - Implemented JWT-based authentication with role-based access control (RBAC)
 - Added user roles: admin, uploader, and user
 - Restricted sample uploading to admin and uploader roles only
 - Added session-based authentication for frontend compatibility
 - Created authentication middleware and decorators
 - Added `flagged_contaminants` field to sample schema

### Fixed
 - Resolved MongoDB ObjectId conversion errors and Docker build issues
 - Added missing dependencies and corrected schema mismatches
 - Fixed authentication mismatch between backend and frontend
 - Resolved API authentication issues and improved session handling
 - Fixed HTML file rendering and resolved path mismatches between database and web serving

### Changed
 - Updated eyrie-popup parser for correct TSV parsing and improved taxonomic data processing
 - Changed Krona plot sizing and card layouts
 - Updated endpoints for proper role-based access and enhanced error handling
 - Changed taxonomic data structure with top species abundance information
 - Updated sample timestamps for contamination flag changes
