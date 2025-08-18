"""
Google Drive Manager for PhotoSight.

Handles all Google Drive operations including authentication,
folder management, and file operations.
"""

import os
import json
import logging
from pathlib import Path
from typing import Optional, Dict, Any, List
from datetime import datetime
import mimetypes

from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload, MediaIoBaseDownload

from .chunked_upload import ChunkedUploader, BatchUploader, UploadConfig

logger = logging.getLogger(__name__)


class GoogleDriveManager:
    """Manages Google Drive operations for PhotoSight."""
    
    SCOPES = ['https://www.googleapis.com/auth/drive.file']
    
    def __init__(self, 
                 service_account_file: Optional[str] = None,
                 root_folder_name: str = "PhotoSight"):
        """
        Initialize Google Drive manager.
        
        Args:
            service_account_file: Path to service account JSON file
            root_folder_name: Name of root folder in Drive
        """
        # Get service account file from env or parameter
        self.service_account_file = (
            service_account_file or 
            os.getenv('GOOGLE_SERVICE_ACCOUNT_FILE')
        )
        
        if not self.service_account_file:
            raise ValueError(
                "Service account file required. Set GOOGLE_SERVICE_ACCOUNT_FILE "
                "environment variable or pass service_account_file parameter."
            )
            
        self.root_folder_name = root_folder_name
        self.service = None
        self.root_folder_id = None
        self.uploader = None
        self.batch_uploader = None
        
        # Initialize service
        self._initialize_service()
        
    def _initialize_service(self):
        """Initialize Google Drive API service."""
        try:
            # Load service account credentials
            credentials = service_account.Credentials.from_service_account_file(
                self.service_account_file,
                scopes=self.SCOPES
            )
            
            # Build Drive service
            self.service = build('drive', 'v3', credentials=credentials)
            
            # Initialize uploaders
            upload_config = UploadConfig(
                chunk_size=5 * 1024 * 1024,  # 5MB chunks
                max_retries=5,
                initial_backoff=1.0
            )
            self.uploader = ChunkedUploader(self.service, upload_config)
            self.batch_uploader = BatchUploader(self.service, upload_config)
            
            # Setup root folder
            self.root_folder_id = self._get_or_create_folder(self.root_folder_name)
            
            logger.info(f"Google Drive manager initialized with root folder: {self.root_folder_name}")
            
        except Exception as e:
            logger.error(f"Failed to initialize Google Drive service: {e}")
            raise
            
    def _get_or_create_folder(self, 
                             folder_name: str, 
                             parent_id: Optional[str] = None) -> str:
        """
        Get or create a folder in Google Drive.
        
        Args:
            folder_name: Name of the folder
            parent_id: Parent folder ID (None for root)
            
        Returns:
            Folder ID
        """
        try:
            # Search for existing folder
            query = f"name='{folder_name}' and mimeType='application/vnd.google-apps.folder'"
            if parent_id:
                query += f" and '{parent_id}' in parents"
            else:
                query += " and 'root' in parents"
                
            results = self.service.files().list(
                q=query,
                spaces='drive',
                fields='files(id, name)'
            ).execute()
            
            files = results.get('files', [])
            
            if files:
                # Folder exists
                folder_id = files[0]['id']
                logger.debug(f"Found existing folder: {folder_name} (ID: {folder_id})")
                return folder_id
            else:
                # Create new folder
                file_metadata = {
                    'name': folder_name,
                    'mimeType': 'application/vnd.google-apps.folder'
                }
                if parent_id:
                    file_metadata['parents'] = [parent_id]
                    
                folder = self.service.files().create(
                    body=file_metadata,
                    fields='id'
                ).execute()
                
                folder_id = folder['id']
                logger.info(f"Created new folder: {folder_name} (ID: {folder_id})")
                return folder_id
                
        except HttpError as e:
            logger.error(f"Error managing folder {folder_name}: {e}")
            raise
            
    def organize_by_date(self, create_year_folders: bool = True) -> Dict[str, str]:
        """
        Create date-based folder structure.
        
        Args:
            create_year_folders: Whether to create year/month structure
            
        Returns:
            Dict mapping date strings to folder IDs
        """
        folder_structure = {}
        
        if not create_year_folders:
            return {'/': self.root_folder_id}
            
        try:
            # Create structure for current and past years
            current_year = datetime.now().year
            
            for year in range(start_year, current_year + 1):
                year_folder_id = self._get_or_create_folder(
                    str(year), 
                    self.root_folder_id
                )
                folder_structure[str(year)] = year_folder_id
                
                # Create month folders
                for month in range(1, 13):
                    month_name = datetime(year, month, 1).strftime('%B')
                    month_folder_id = self._get_or_create_folder(
                        f"{month:02d}_{month_name}",
                        year_folder_id
                    )
                    folder_structure[f"{year}/{month:02d}"] = month_folder_id
                    
            logger.info(f"Created date-based folder structure with {len(folder_structure)} folders")
            return folder_structure
            
        except Exception as e:
            logger.error(f"Failed to create folder structure: {e}")
            raise
            
    def upload_photo(self, 
                    file_path: str,
                    folder_id: Optional[str] = None,
                    metadata: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
        """
        Upload a photo to Google Drive.
        
        Args:
            file_path: Path to photo file
            folder_id: Target folder ID (uses root if None)
            metadata: Additional metadata to store
            
        Returns:
            File metadata dict or None if failed
        """
        if folder_id is None:
            folder_id = self.root_folder_id
            
        # Upload with retry logic
        result = self.uploader.upload_with_retry(file_path, folder_id)
        
        if result and metadata:
            # Update file with custom properties
            self._update_file_metadata(result['id'], metadata)
            
        return result
        
    def upload_batch(self,
                    photo_paths: List[str],
                    folder_id: Optional[str] = None,
                    max_parallel: int = 3) -> Dict[str, Any]:
        """
        Upload multiple photos in batch.
        
        Args:
            photo_paths: List of photo file paths
            folder_id: Target folder ID
            max_parallel: Max parallel uploads
            
        Returns:
            Results dict with success/failed lists
        """
        if folder_id is None:
            folder_id = self.root_folder_id
            
        # Convert to Path objects
        files = [Path(p) for p in photo_paths if Path(p).exists()]
        
        if not files:
            logger.warning("No valid files to upload")
            return {'success': [], 'failed': photo_paths}
            
        return self.batch_uploader.upload_batch(files, folder_id, max_parallel)
        
    def _update_file_metadata(self, file_id: str, metadata: Dict[str, Any]):
        """Update file with custom metadata properties."""
        try:
            # Google Drive properties have limitations
            # Convert metadata to storable format
            properties = {}
            for key, value in metadata.items():
                if isinstance(value, (str, int, float, bool)):
                    properties[key] = str(value)
                elif isinstance(value, datetime):
                    properties[key] = value.isoformat()
                    
            if properties:
                self.service.files().update(
                    fileId=file_id,
                    body={'properties': properties}
                ).execute()
                
        except Exception as e:
            logger.warning(f"Failed to update metadata for {file_id}: {e}")
            
    def download_photo(self, 
                      file_id: str,
                      output_path: str) -> bool:
        """
        Download a photo from Google Drive.
        
        Args:
            file_id: Google Drive file ID
            output_path: Local path to save file
            
        Returns:
            True if successful
        """
        try:
            request = self.service.files().get_media(fileId=file_id)
            
            with open(output_path, 'wb') as f:
                downloader = MediaIoBaseDownload(f, request)
                done = False
                while not done:
                    status, done = downloader.next_chunk()
                    if status:
                        progress = int(status.progress() * 100)
                        logger.debug(f"Download progress: {progress}%")
                        
            logger.info(f"Downloaded file {file_id} to {output_path}")
            return True
            
        except HttpError as e:
            logger.error(f"Failed to download {file_id}: {e}")
            return False
            
    def search_photos(self,
                     query: Optional[str] = None,
                     folder_id: Optional[str] = None,
                     date_range: Optional[tuple] = None) -> List[Dict[str, Any]]:
        """
        Search for photos in Google Drive.
        
        Args:
            query: Search query string
            folder_id: Limit to specific folder
            date_range: Tuple of (start_date, end_date)
            
        Returns:
            List of file metadata dicts
        """
        try:
            # Build query
            q_parts = []
            
            # Limit to images
            q_parts.append("(mimeType contains 'image/')")
            
            # Folder constraint
            if folder_id:
                q_parts.append(f"'{folder_id}' in parents")
            elif self.root_folder_id:
                # Search within PhotoSight folder tree
                q_parts.append(f"'{self.root_folder_id}' in parents")
            # Folder constraint (recursive)
            folder_ids = None
            if folder_id:
                folder_ids = self._get_all_descendant_folder_ids(folder_id)
            elif self.root_folder_id:
                folder_ids = self._get_all_descendant_folder_ids(self.root_folder_id)
            if folder_ids:
                parent_query = " or ".join([f"'{fid}' in parents" for fid in folder_ids])
                q_parts.append(f"({parent_query})")
            
            # Date range
            if date_range and len(date_range) == 2:
                start_date, end_date = date_range
                if start_date:
                    q_parts.append(f"modifiedTime >= '{start_date.isoformat()}Z'")
                if end_date:
                    q_parts.append(f"modifiedTime <= '{end_date.isoformat()}Z'")
                    
            # Custom query
            if query:
                q_parts.append(f"fullText contains '{query}'")
                
            full_query = " and ".join(q_parts)
            
            # Execute search
            results = []
            page_token = None
            
            while True:
                response = self.service.files().list(
                    q=full_query,
                    spaces='drive',
                    fields='nextPageToken, files(id, name, size, mimeType, modifiedTime, properties, webViewLink)',
                    pageToken=page_token,
                    pageSize=100
                ).execute()
                
                results.extend(response.get('files', []))
                page_token = response.get('nextPageToken')
                
                if not page_token:
                    break
                    
            logger.info(f"Found {len(results)} photos matching search criteria")
            return results
            
        except HttpError as e:
            logger.error(f"Search failed: {e}")
            return []
            
    def delete_photo(self, file_id: str) -> bool:
        """
        Delete a photo from Google Drive.
        
        Args:
            file_id: Google Drive file ID
            
        Returns:
            True if successful
        """
        try:
            self.service.files().delete(fileId=file_id).execute()
            logger.info(f"Deleted file {file_id}")
            return True
        except HttpError as e:
            logger.error(f"Failed to delete {file_id}: {e}")
            return False
            
    def get_storage_quota(self) -> Dict[str, Any]:
        """
        Get Google Drive storage quota information.
        
        Returns:
            Dict with quota information
        """
        try:
            about = self.service.about().get(fields='storageQuota').execute()
            quota = about.get('storageQuota', {})
            
            return {
                'limit': int(quota.get('limit', 0)),
                'usage': int(quota.get('usage', 0)),
                'usage_in_drive': int(quota.get('usageInDrive', 0)),
                'usage_in_trash': int(quota.get('usageInDriveTrash', 0))
            }
            
        except HttpError as e:
            logger.error(f"Failed to get quota: {e}")
            return {}
            
    def share_photo(self,
                   file_id: str,
                   email: Optional[str] = None,
                   link_type: str = 'view') -> Optional[str]:
        """
        Create a shareable link for a photo.
        
        Args:
            file_id: Google Drive file ID
            email: Email to share with (optional)
            link_type: 'view' or 'edit'
            
        Returns:
            Shareable link or None
        """
        try:
            # Create permission
            permission = {
                'type': 'anyone' if not email else 'user',
                'role': 'reader' if link_type == 'view' else 'writer'
            }
            
            if email:
                permission['emailAddress'] = email
                
            self.service.permissions().create(
                fileId=file_id,
                body=permission
            ).execute()
            
            # Get the web link
            file = self.service.files().get(
                fileId=file_id,
                fields='webViewLink'
            ).execute()
            
            link = file.get('webViewLink')
            logger.info(f"Created shareable link for {file_id}")
            return link
            
        except HttpError as e:
            logger.error(f"Failed to share {file_id}: {e}")
            return None