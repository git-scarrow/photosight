"""
Oracle Database Configuration for PhotoSight
Updated to use environment variables - no hardcoded secrets
"""

import os
import oracledb
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables from .env file
env_path = Path(__file__).parent.parent.parent / '.env'
load_dotenv(env_path)

class OracleConfig:
    """Oracle database configuration using environment variables"""
    
    # Connection parameters from environment
    USER = os.getenv('ORACLE_USER')
    PASSWORD = os.getenv('ORACLE_PASSWORD')
    TNS_NAME = os.getenv('ORACLE_DSN', 'photosightdb_high')
    WALLET_PASSWORD = os.getenv('ORACLE_WALLET_PASSWORD')
    
    # Wallet configuration
    WALLET_PATH = os.getenv('ORACLE_TNS_ADMIN', '/home/sam/git/photosight/wallet')
    TNS_ADMIN = os.getenv('ORACLE_TNS_ADMIN', '/home/sam/git/photosight/wallet')
    
    # Oracle Instant Client (auto-detected on Arch Linux)
    CLIENT_PATH = os.getenv('ORACLE_CLIENT_PATH', '/usr/lib')
    
    # SQLAlchemy URL from environment
    DATABASE_URL = os.getenv('DATABASE_URL')
    
    @classmethod
    def init_oracle_client(cls):
        """Initialize Oracle client in thick mode for wallet support"""
        try:
            oracledb.init_oracle_client(
                lib_dir=cls.CLIENT_PATH,
                config_dir=cls.TNS_ADMIN
            )
            return True
        except Exception as e:
            print(f"Warning: Could not initialize Oracle thick mode: {e}")
            return False
    
    @classmethod
    def get_connection(cls):
        """Get Oracle database connection using wallet"""
        # Ensure thick mode is initialized
        if not hasattr(cls, '_thick_mode_initialized'):
            cls._thick_mode_initialized = cls.init_oracle_client()
        
        # Ensure TNS_ADMIN is set in environment
        os.environ['TNS_ADMIN'] = cls.TNS_ADMIN
        
        return oracledb.connect(
            user=cls.USER,
            password=cls.PASSWORD,
            dsn=cls.TNS_NAME,
            config_dir=cls.TNS_ADMIN,
            wallet_location=cls.WALLET_PATH,
            wallet_password=cls.WALLET_PASSWORD
        )
    
    @classmethod
    def get_sqlalchemy_engine(cls):
        """Get SQLAlchemy engine for Oracle"""
        from sqlalchemy import create_engine
        
        # Initialize thick mode first
        cls.init_oracle_client()
        
        # Create engine with thick mode parameters
        return create_engine(
            cls.DATABASE_URL,
            thick_mode={
                "lib_dir": cls.CLIENT_PATH,
                "config_dir": cls.TNS_ADMIN
            }
        )