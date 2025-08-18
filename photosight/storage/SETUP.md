# Google Drive Storage Backend Setup Guide

This guide walks through setting up Google Drive as a storage backend for PhotoSight.

## Prerequisites

- Google Cloud Platform account
- Google Drive API enabled
- Python 3.8+ with pip

## Step 1: Create Service Account

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create a new project or select existing
3. Navigate to **APIs & Services** > **Credentials**
4. Click **Create Credentials** > **Service Account**
5. Fill in service account details:
   - Name: `photosight-storage`
   - ID: `photosight-storage`
   - Description: PhotoSight Google Drive storage backend

## Step 2: Generate Service Account Key

1. Click on the created service account
2. Go to **Keys** tab
3. Click **Add Key** > **Create New Key**
4. Select **JSON** format
5. Download and save as `photosight-service-account-key.json`
6. Place in project root directory

## Step 3: Enable Google Drive API

1. Navigate to **APIs & Services** > **Library**
2. Search for "Google Drive API"
3. Click and enable the API

## Step 4: Set Up Folder Structure

Create the following folder structure in Google Drive:

```
PhotoSight/
├── RAW/          # Original RAW files
├── Processed/    # Edited photos
├── Thumbnails/   # Generated thumbnails
└── Projects/     # Project-specific folders
    └── Enneagram/  # Example project
```

## Step 5: Share Folders with Service Account

1. Get service account email from credentials JSON (e.g., `photosight-storage@project.iam.gserviceaccount.com`)
2. Share each folder with the service account email with **Editor** permissions
3. Note the folder IDs from the sharing URLs

## Step 6: Configure Environment Variables

Create a `.env` file in project root:

```bash
# Oracle Database Configuration
ORACLE_USER=your_oracle_user
ORACLE_PASSWORD=your_oracle_password
ORACLE_WALLET_PATH=/path/to/oracle/wallet
TNS_ADMIN=/path/to/oracle/wallet
ORACLE_CLIENT_PATH=/path/to/oracle/client

# Google Drive Folder IDs
PHOTOSIGHT_MAIN_FOLDER_ID=1ABC...xyz
PHOTOSIGHT_RAW_FOLDER_ID=1DEF...123
PHOTOSIGHT_PROCESSED_FOLDER_ID=1GHI...456
PHOTOSIGHT_THUMBNAILS_FOLDER_ID=1JKL...789
PHOTOSIGHT_ENNEAGRAM_FOLDER_ID=1MNO...012

# Optional: Service account path (if not in root)
GOOGLE_SERVICE_ACCOUNT_PATH=/path/to/service-account-key.json
```

## Step 7: Install Dependencies

```bash
pip install -r requirements.txt
```

## Step 8: Test Connection

```python
from photosight.storage.gdrive_manager import GoogleDriveManager

# Initialize manager
manager = GoogleDriveManager()

# Test authentication
if manager.authenticate():
    print("✅ Successfully authenticated with Google Drive")
    
    # List folders to verify access
    folders = manager.list_folders()
    print(f"Found {len(folders)} folders")
else:
    print("❌ Authentication failed")
```

## Usage Examples

### Upload Single Photo

```python
from photosight.storage.gdrive_manager import GoogleDriveManager

manager = GoogleDriveManager()
manager.authenticate()

# Upload RAW photo
photo = manager.upload_raw_photo("/path/to/DSC01234.ARW")
if photo:
    print(f"Uploaded: {photo.name} (ID: {photo.file_id})")
```

### Batch Upload with Progress

```python
from pathlib import Path
from photosight.storage.gdrive_manager import GoogleDriveManager

manager = GoogleDriveManager(use_chunked_upload=True)
manager.authenticate()

# Upload all RAW files from directory
raw_files = list(Path("/path/to/photos").glob("*.ARW"))
if manager.batch_uploader:
    results = manager.batch_uploader.upload_batch(
        files=raw_files,
        folder_id=manager.folder_ids['raw'],
        max_parallel=3
    )
    print(f"Uploaded: {len(results['success'])}, Failed: {len(results['failed'])}")
```

### Download Photo

```python
# Get download link
download_url = manager.get_download_link(file_id)

# Or download as bytes for processing
photo_data = manager.download_photo_stream(file_id)
```

## Storage Architecture

```
┌─────────────┐     ┌──────────────┐     ┌──────────────┐
│   Client    │────▶│  PhotoSight  │────▶│ Google Drive │
│   (Web/CLI) │     │   Backend    │     │   Storage    │
└─────────────┘     └──────────────┘     └──────────────┘
                            │
                            ▼
                    ┌──────────────┐
                    │    Oracle    │
                    │   Database   │
                    │  (Metadata)  │
                    └──────────────┘
```

- **Oracle Database**: Stores photo metadata, EXIF data, analysis results
- **Google Drive**: Stores actual photo files (RAW, processed, thumbnails)
- **PhotoSight Backend**: Manages sync between database and storage

## Security Best Practices

1. **Never commit credentials** to version control
2. Store service account JSON in secure location
3. Use environment variables for all sensitive data
4. Implement proper access controls on Google Drive folders
5. Regularly rotate service account keys
6. Monitor API usage and quotas

## Troubleshooting

### Authentication Errors

```bash
# Check service account file exists
ls -la photosight-service-account-key.json

# Verify JSON is valid
python -m json.tool photosight-service-account-key.json
```

### Permission Denied

- Ensure folders are shared with service account email
- Check service account has Editor permissions
- Verify API is enabled in Google Cloud Console

### Upload Failures

- Check network connectivity
- Verify file exists and is readable
- Monitor Google Drive API quotas
- Enable debug logging:

```python
import logging
logging.basicConfig(level=logging.DEBUG)
```

## API Quotas and Limits

- **Upload**: 750 GB per day
- **Download**: 10 TB per day
- **Queries**: 1,000 requests per 100 seconds
- **File size**: 5 TB maximum

## Support

For issues or questions:
1. Check logs in `photosight.log`
2. Review Google Cloud Console for API errors
3. Open issue on GitHub with details