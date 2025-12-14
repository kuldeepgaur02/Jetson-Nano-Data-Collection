"""
Cloud SQL Database Manager
- Auto-creates tables based on discovered schema
- Handles data insertion with timestamps
- One-time table creation logic
"""

import logging
import sqlalchemy
from sqlalchemy import create_engine, MetaData, Table, Column, Integer, String, Float, DateTime, Boolean, Text
from sqlalchemy.exc import SQLAlchemyError
import pandas as pd
from typing import Dict, Any
from datetime import datetime

logger = logging.getLogger(__name__)


class CloudDBManager:
    """Manages Cloud SQL database operations"""
    
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.engine = None
        self.metadata = MetaData()
        self.table_name = config.get('table_name', 'hmi_daily_data')
        self.table_created = False
        
    def connect(self):
        """Connect to Cloud SQL database"""
        try:
            db_type = self.config.get('type', 'mysql')
            host = self.config.get('host')
            port = self.config.get('port', 3306)
            database = self.config.get('database')
            username = self.config.get('username')
            password = self.config.get('password')
            use_ssl = self.config.get('use_ssl', False)
            
            # Create connection string
            if db_type == 'mysql':
                conn_str = f"mysql+pymysql://{username}:{password}@{host}:{port}/{database}"
            elif db_type == 'postgresql':
                conn_str = f"postgresql://{username}:{password}@{host}:{port}/{database}"
            else:
                logger.error(f"Unsupported database type: {db_type}")
                return False
            
            # Add SSL parameters if needed
            connect_args = {}
            if use_ssl:
                ssl_ca = self.config.get('ssl_ca')
                ssl_cert = self.config.get('ssl_cert')
                ssl_key = self.config.get('ssl_key')
                
                if ssl_ca:
                    connect_args['ssl'] = {
                        'ca': ssl_ca,
                        'cert': ssl_cert,
                        'key': ssl_key
                    }
            
            self.engine = create_engine(conn_str, connect_args=connect_args)
            
            # Test connection
            with self.engine.connect() as conn:
                conn.execute(sqlalchemy.text("SELECT 1"))
            
            logger.info(f"Connected to Cloud SQL database at {host}:{port}/{database}")
            return True
            
        except Exception as e:
            logger.error(f"Cloud SQL connection error: {e}")
            return False
    
    def disconnect(self):
        """Disconnect from database"""
        if self.engine:
            self.engine.dispose()
            logger.info("Disconnected from Cloud SQL")
    
    def table_exists(self) -> bool:
        """Check if table already exists"""
        try:
            with self.engine.connect() as conn:
                result = conn.execute(
                    sqlalchemy.text(
                        f"SELECT COUNT(*) FROM information_schema.tables "
                        f"WHERE table_name = '{self.table_name}'"
                    )
                )
                count = result.scalar()
                return count > 0
        except Exception as e:
            logger.error(f"Error checking table existence: {e}")
            return False
    
    def create_table_from_schema(self, schema: Dict[str, str], timestamp_column: str = 'collection_timestamp'):
        """
        Create table if it doesn't exist
        This runs ONLY ONCE when table doesn't exist
        """
        try:
            # Check if table already exists
            if self.table_exists():
                logger.info(f"Table '{self.table_name}' already exists. Skipping creation.")
                self.table_created = True
                return True
            
            logger.info(f"Table '{self.table_name}' does not exist. Creating...")
            
            # Define columns based on schema
            columns = [
                Column('id', Integer, primary_key=True, autoincrement=True),
                Column(timestamp_column, DateTime, nullable=False, default=datetime.now)
            ]
            
            # Add columns from schema
            for col_name, col_type in schema.items():
                if col_type == 'INTEGER':
                    columns.append(Column(col_name, Integer))
                elif col_type == 'FLOAT':
                    columns.append(Column(col_name, Float))
                elif col_type == 'BOOLEAN':
                    columns.append(Column(col_name, Boolean))
                elif col_type == 'DATETIME':
                    columns.append(Column(col_name, DateTime))
                elif col_type == 'TEXT':
                    columns.append(Column(col_name, Text))
                else:
                    columns.append(Column(col_name, String(255)))
            
            # Create table
            table = Table(self.table_name, self.metadata, *columns)
            self.metadata.create_all(self.engine)
            
            logger.info(f"Table '{self.table_name}' created successfully with {len(columns)} columns")
            self.table_created = True
            return True
            
        except Exception as e:
            logger.error(f"Error creating table: {e}")
            return False
    
    def insert_data(self, df: pd.DataFrame, add_timestamp: bool = True, timestamp_column: str = 'collection_timestamp'):
        """
        Insert data into Cloud SQL table
        Adds timestamp automatically
        """
        try:
            if df.empty:
                logger.warning("No data to insert (empty DataFrame)")
                return False
            
            # Add collection timestamp
            if add_timestamp and timestamp_column not in df.columns:
                df[timestamp_column] = datetime.now()
            
            # Insert data
            rows_inserted = df.to_sql(
                name=self.table_name,
                con=self.engine,
                if_exists='append',
                index=False,
                method='multi'
            )
            
            logger.info(f"Inserted {len(df)} rows into '{self.table_name}'")
            return True
            
        except Exception as e:
            logger.error(f"Error inserting data: {e}")
            return False
    
    def get_table_info(self) -> Dict[str, Any]:
        """Get information about the table"""
        try:
            with self.engine.connect() as conn:
                # Get column information
                result = conn.execute(
                    sqlalchemy.text(
                        f"SELECT column_name, data_type "
                        f"FROM information_schema.columns "
                        f"WHERE table_name = '{self.table_name}'"
                    )
                )
                columns = {row[0]: row[1] for row in result}
                
                # Get row count
                result = conn.execute(sqlalchemy.text(f"SELECT COUNT(*) FROM {self.table_name}"))
                row_count = result.scalar()
                
                return {
                    'table_name': self.table_name,
                    'columns': columns,
                    'row_count': row_count
                }
        except Exception as e:
            logger.error(f"Error getting table info: {e}")
            return {}
    
    def validate_data(self, df: pd.DataFrame) -> bool:
        """Validate data before insertion"""
        if df.empty:
            logger.warning("DataFrame is empty")
            return False
        
        if df.isnull().all().all():
            logger.warning("DataFrame contains only null values")
            return False
        
        logger.info(f"Data validation passed: {len(df)} rows, {len(df.columns)} columns")
        return True
    
    def handle_duplicates(self, df: pd.DataFrame, subset_columns: list = None) -> pd.DataFrame:
        """Remove duplicate rows"""
        if subset_columns:
            df_clean = df.drop_duplicates(subset=subset_columns)
        else:
            df_clean = df.drop_duplicates()
        
        duplicates_removed = len(df) - len(df_clean)
        if duplicates_removed > 0:
            logger.info(f"Removed {duplicates_removed} duplicate rows")
        
        return df_clean


class CloudDBManagerFactory:
    """Factory to create Cloud DB Manager instances"""
    
    @staticmethod
    def create(config: Dict[str, Any]) -> CloudDBManager:
        """Create and connect Cloud DB Manager"""
        manager = CloudDBManager(config)
        if manager.connect():
            return manager
        else:
            raise ConnectionError("Failed to connect to Cloud SQL database")