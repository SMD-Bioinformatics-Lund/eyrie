# Eyrie

A modern web-based application for managing 16S and ITS sequencing classification sample results. Built with Flask and MongoDB.

## Quick Start

### 1. Installation

Clone and start the application using Docker:

```bash
# Clone the repository
git clone https://github.com/SMD-Bioinformatics-Lund/eyrie
cd eyrie

# Start the application
docker-compose -f docker-compose.dev.yml --env-file environment.dev up -d --build
```

### 2. Access the Application

- **Web Interface**: http://localhost:3000
- **API**: http://localhost:3000/api
- **Login**: Username `admin` / Password `admin`

### 3. Upload Sample Data

Install and use the eyrie-cli tool to upload sample data:

```bash
# Install eyrie-cli
cd tools/eyrie-cli
pip install -e .
cd ../..

# Upload sample data
eyrie-cli upload --sample data/test/barcode01_config.yaml --api http://localhost:3000/api --username admin --password admin

# Upload sequencing run data
eyrie-cli upload --sequencing-run-metadata report.md --sequencing-run-id RUN123 --api http://localhost:3000/api --username admin --password admin
```

**For detailed eyrie-cli usage, configuration, and examples**, see [tools/eyrie-cli/README.md](tools/eyrie-cli/README.md)

### 4. Stop the Application

```bash
docker-compose -f docker-compose.dev.yml down
```

## Key Features

- **Sample Management**: View, search, and manage sequencing samples with comprehensive metadata
- **Sequencing Run Management**: Aggregated statistics and pipeline data for sequencing runs
- **Quality Control**: Interactive QC status updates with comment tracking
- **Contamination Flagging**: Automated detection and manual flagging of contaminant species
- **Trends Analysis**: Time-based visualization of sample metrics and quality trends
- **Negative Controls**: Automatic display of negative controls from the same sequencing run
- **Multi-view Sample Analysis**: Overview, Classification, and Quality Control views
- **Role-based Access**: Admin, uploader, and user roles with appropriate permissions
- **Data Upload Tool**: CLI tool (eyrie-cli) for processing and uploading analysis results

## Production Deployment

### Apache Reverse Proxy

For production deployment behind Apache:

```bash
# Enable required modules
sudo a2enmod proxy proxy_http headers

# Include proxy configuration in virtual host
Include /path/to/eyrie/apache-proxy.conf

# Start production containers
docker-compose -f docker-compose.yml --env-file environment.prod up -d
```

Application will be available at `/eyrie` on your domain, with the API at `/eyrie/api`. The API also answers at `/api` on the container's own port, for eyrie-cli running on the same server.

### Moving from eyrie-backend and eyrie-frontend

Up to 0.6, Eyrie ran as two containers, `eyrie-backend` and `eyrie-frontend`, on two ports. It now runs as one container, `eyrie`, on one port:

1. Back up MongoDB. The database and its documents don't change.
2. Update `docker-compose.yml` and your environment file from this repository. `EYRIE_HOST_PORT` replaces `FRONTEND_HOST_PORT` and `BACKEND_HOST_PORT`, and `INTERNAL_BACKEND_URL`, `EXTERNAL_API_URL`, `BACKEND_BASE_PATH`, `FRONTEND_VERSION` and `BACKEND_VERSION` are no longer used. Keep your `SECRET_KEY`, `JWT_SECRET` and `EXTERNAL_BASE_PATH`.
3. Replace the two `ProxyPass` rules in Apache with the one in `apache-proxy.conf`.
4. Point eyrie-cli, eyrie-popup and other API clients that used the backend's port at the new port (`--api http://host:5810/api`), or at `https://your-domain/eyrie/api`.
5. `docker-compose --env-file environment.prod down --remove-orphans`, then `docker-compose --env-file environment.prod up -d`. Without `--remove-orphans` the old containers keep running and hold the port.

## Architecture

- **Eyrie** (Flask): one app with the web interface (server-side rendering) and the JSON API under `/api`, on gunicorn
- **Database** (MongoDB): Sample data and user management
- **Upload Tool** (eyrie-cli): CLI tool for data processing and upload

## Data Structure

### Analysis Files

Mount your pipeline output files in `analysis-files/`:

```
analysis-files/results/trana/
├── fastqc/              # Quality control reports  
├── krona/               # Taxonomic classification plots
├── nanoplot_processed/  # Quality plots (processed reads)
├── nanoplot_unprocessed/# Quality plots (raw reads)
├── results/             # Abundance data (TSV files)
└── pipeline_info/       # Pipeline execution data
```

### Sample Upload Workflow

1. **Generate Config**: Create YAML configuration for sample
2. **Upload Sample Data**: Process and upload analysis results
3. **Upload Metadata**: Add sample metadata (TSV/CSV)
4. **Upload Pipeline Data**: Add sequencing run pipeline information

See [tools/eyrie-cli/README.md](tools/eyrie-cli/README.md) for detailed documentation.

## Project Structure

```
eyrie/
├── eyrie/                      # The application
│   ├── api/                    # JSON API (Flask blueprint under /api)
│   │   ├── database/           # Database operations
│   │   ├── models/             # Pydantic request models
│   │   └── routes/             # API endpoints
│   ├── web/                    # Pages
│   │   ├── blueprints/         # Page components
│   │   └── shared/             # Shared assets
│   ├── app.py                  # Creates the Flask app from both
│   └── wsgi.py                 # gunicorn entry point
├── tests/                      # Tests
├── Dockerfile                  # The eyrie image
├── tools/                      # Processing tools
│   └── eyrie-cli/              # Sample upload CLI tool
├── docker-compose.yml          # Production deployment
├── docker-compose.dev.yml      # Development deployment
├── environment.prod            # Production environment
├── environment.dev             # Development environment
└── apache-proxy.conf           # Apache configuration
```

## API Documentation

### Authentication Endpoints
- `POST /api/auth/login` - User login, returning a token for `Authorization: Bearer`
- `GET /api/auth/current-user` - Get current user info

The API accepts the token as `Authorization: Bearer <token>`, or the pages' login cookie.

### Sample Endpoints (Authentication required)
- `GET /api/samples` - List all samples
- `GET /api/sample/{sample_id}` - Get sample details
- `GET /api/sample/{sample_id}/negative-controls` - Get negative control samples
- `GET /api/sample/{sample_id}/classification` - Get the sample's hits flagged against negative controls and spike species
- `POST /api/samples` - Create new sample (admin/uploader only)
- `PUT /api/sample/{sample_id}` - Create or update sample (admin/uploader only)
- `PATCH /api/sample/{sample_id}` - Update a sample's name, LIMS ID, classification, pipeline software or metadata (admin/uploader only)
- `PUT /api/sample/{sample_id}/qc` - Update QC status
- `PUT /api/sample/{sample_id}/category` - Update category (admin only)
- `PUT /api/sample/{sample_id}/comment` - Add a comment
- `PUT /api/sample/{sample_id}/species-flags` - Update species flags

### Seqrun Endpoints (Authentication required)
- `GET /api/seqruns` - List all sequencing runs with statistics
- `GET /api/seqruns/{seqrun_id}` - Get sequencing run details with samples and pipeline data
- `PUT /api/seqruns/{seqrun_id}` - Create or update sequencing run data (admin/uploader only)
- `POST /api/seqruns/{seqrun_id}/flag-contamination` - Flag a species as contamination in all samples of the run (admin/uploader only)

### Trends Endpoints (Authentication required)
- `GET /api/trends/data` - Get trends analysis data with filtering and grouping options

### Admin Endpoints (Admin access required)
- `GET /api/admin/users` - List all users
- `POST /api/admin/users` - Create new user
- `PUT /api/admin/users/{user_id}` - Update user
- `DELETE /api/admin/users/{user_id}` - Delete user

### Health Check
- `GET /health` and `GET /api/system/health` - Application health status, without login

## Security

### Authentication
- **Application-level authentication**: Users stored in MongoDB collections, not MongoDB root users
- **JWT-based session management**: Secure token-based sessions
- **Role-based access control**: Three user roles (admin, uploader, user)
- **Protected API endpoints**: Authentication required for most operations
- **Session timeout management**: Configurable token expiration
- **Pre-configured users**: Default users created via init-mongo.js (admin/admin, uploader/uploader, user/user)

### Data Protection
- Input validation and sanitization
- SQL injection protection via MongoDB
- File upload restrictions

### Best Practices
- **Change default credentials immediately**: Default users (admin/admin, uploader/uploader, user/user) should be changed or removed in production
- **Use environment variables for sensitive configuration**: Store secrets in environment files, not code
- **Enable HTTPS in production**: Configure Apache proxy with SSL/TLS
- **Regular security updates**: Keep Docker images and dependencies current
- **Monitor application logs**: Watch for failed authentication attempts and suspicious activity
- **Network isolation**: MongoDB runs on Docker internal network, not exposed externally

## Configuration

### Environment Variables

Key configuration options:

**Database:**
- `MONGO_INITDB_DATABASE`: Initial database name (default: eyrie)
- `MONGO_URI`: MongoDB connection string (default: mongodb://mongodb:27017/eyrie)

**Authentication:**
- `SECRET_KEY`: Flask session signing key
- `JWT_SECRET`: JWT signing key for token authentication
- `JWT_EXPIRATION_HOURS`: Token expiration time in hours (default: 24)
- `JWT_COOKIE_SECURE`: Set to `true` for HTTPS (production), `false` for HTTP (development)

**Application:**
- `EXTERNAL_BASE_PATH`: Path Eyrie is served under behind the proxy, e.g. `/eyrie` (default: none)
- `EYRIE_HOST_PORT`: Host port for the container (default: 3000)
- `WEB_CONCURRENCY`: Number of gunicorn worker processes (default: 2)

Edit values as needed for your deployment.

## Development

Run Eyrie with `docker-compose -f docker-compose.dev.yml --env-file environment.dev up -d --build`, or install it with `pip install -e .[dev]`.

The tests that load pages need a MongoDB they can empty, given by `EYRIE_TEST_MONGO_URI`. Never point it at a MongoDB with data you want to keep:

```bash
docker run -d --rm --name eyrie-test-mongo -p 127.0.0.1:27018:27017 mongo:5.0
EYRIE_TEST_MONGO_URI=mongodb://127.0.0.1:27018 python -m pytest tests
```

Without it, those tests are skipped.

## Contributing

1. Fork the repository
2. Create a feature branch: `git checkout -b feature-name`
3. Make changes and test thoroughly
4. Submit a pull request with clear description

## License

This project is licensed under the ![License](https://img.shields.io/github/license/SMD-Bioinformatics-Lund/eyrie) - see the [LICENSE](LICENSE) file for details.

## Support

Ryan Kennedy (ryan.kennedy@skane.se)

## Version

Current version: ![Version](https://img.shields.io/github/v/release/SMD-Bioinformatics-Lund/eyrie)

## Docker Hub

Official images are available on Docker Hub:
- [Eyrie](https://hub.docker.com/r/clinicalgenomicslund/eyrie)
- [Frontend](https://hub.docker.com/r/clinicalgenomicslund/eyrie-frontend) and [Backend](https://hub.docker.com/r/clinicalgenomicslund/eyrie-backend): up to 0.6, no longer updated
- [eyrie-cli Tool](https://hub.docker.com/r/clinicalgenomicslund/eyrie-cli)
