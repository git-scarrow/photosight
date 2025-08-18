"""
Oracle Database Configuration for PhotoSight
Updated: 2025-07-24 - Using verified working configuration
"""

import os
import oracledb
from pathlib import Path
from dotenv import load_dotenv

# Load Oracle environment
env_path = Path(__file__).parent.parent.parent / '.env.oracle'
load_dotenv(env_path)

class OracleConfig:
    """Oracle database configuration using verified working settings"""
    
    # Connection parameters - must be set via environment variables
    USER = os.getenv('ORACLE_USER')
    PASSWORD = os.getenv('ORACLE_PASSWORD')
    TNS_NAME = os.getenv('ORACLE_TNS_NAME', 'photosightdb_high')
    
    # Wallet configuration
    WALLET_PATH = os.getenv('ORACLE_WALLET_PATH')
    TNS_ADMIN = os.getenv('TNS_ADMIN')
    
    # Oracle Instant Client
    CLIENT_PATH = os.getenv('ORACLE_CLIENT_PATH')
    
    # SQLAlchemy URL
    DATABASE_URL = os.getenv('PHOTOSIGHT_DATABASE_URL', 
                            f'oracle+oracledb://{USER}:{PASSWORD}@{TNS_NAME}')
    
    @classmethod
    def validate_config(cls):
        """Validate that required environment variables are set."""
        required_vars = {
            'ORACLE_USER': cls.USER,
            'ORACLE_PASSWORD': cls.PASSWORD,
            'ORACLE_WALLET_PATH': cls.WALLET_PATH,
            'TNS_ADMIN': cls.TNS_ADMIN,
            'ORACLE_CLIENT_PATH': cls.CLIENT_PATH
        }
        
        missing = [var for var, value in required_vars.items() if not value]
        if missing:
            raise ValueError(
                f"Missing required environment variables: {', '.join(missing)}. "
                f"Please set these in your .env.oracle file or environment."
            )
    
    @classmethod
    def init_oracle_client(cls):
        """Initialize Oracle client in thick mode for wallet support"""
        cls.validate_config()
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
        cls.validate_config()
        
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
            wallet_password=os.getenv('ORACLE_WALLET_PASSWORD', cls.PASSWORD)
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