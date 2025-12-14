#!/usr/bin/env python3
"""
HMI Daily Data Collector
Runs once per day at specified time
Collects data from HMI and pushes to Cloud SQL
"""

import yaml
import logging
import sys
from pathlib import Path
from datetime import datetime
import pandas as pd
import schedule
import time
from logging.handlers import RotatingFileHandler

from hmi_connector import get_connector
from db_manager import CloudDBManagerFactory


class HMIDataCollector:
    """Main data collector class"""
    
    def __init__(self, config_path: str = 'config.yaml'):
        """Initialize collector with configuration"""
        self.config = self._load_config(config_path)
        self.setup_logging()
        
        # Initialize components
        self.hmi_connector = None
        self.cloud_db = None
        self.schema_discovered = False
        
    def _load_config(self, config_path: str) -> dict:
        """Load YAML configuration file"""
        try:
            with open(config_path, 'r') as f:
                config = yaml.safe_load(f)
            print(f"Configuration loaded from {config_path}")
            return config
        except Exception as e:
            print(f"Error loading config: {e}")
            sys.exit(1)
    
    def setup_logging(self):
        """Setup logging with rotation"""
        log_config = self.config.get('logging', {})
        log_level = getattr(logging, log_config.get('level', 'INFO'))
        log_file = log_config.get('log_file', 'collector.log')
        max_size = log_config.get('max_log_size_mb', 10) * 1024 * 1024
        backup_count = log_config.get('backup_count', 5)
        
        # Create log directory if it doesn't exist
        log_path = Path(log_file)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        
        # Setup root logger
        logger = logging.getLogger()
        logger.setLevel(log_level)
        
        # File handler with rotation
        file_handler = RotatingFileHandler(
            log_file,
            maxBytes=max_size,
            backupCount=backup_count
        )
        file_handler.setLevel(log_level)
        
        # Console handler
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(log_level)
        
        # Formatter
        formatter = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        file_handler.setFormatter(formatter)
        console_handler.setFormatter(formatter)
        
        # Add handlers
        logger.addHandler(file_handler)
        logger.addHandler(console_handler)
        
        logging.info("=" * 80)
        logging.info("HMI Data Collector Started")
        logging.info("=" * 80)
    
    def initialize_connections(self):
        """Initialize HMI and Cloud DB connections"""
        try:
            # Initialize HMI connector
            logging.info("Initializing HMI connector...")
            hmi_config = self.config.get('hmi', {})
            self.hmi_connector = get_connector(hmi_config)
            
            # Initialize Cloud DB
            logging.info("Initializing Cloud SQL connection...")
            cloud_config = self.config.get('cloud_db', {})
            self.cloud_db = CloudDBManagerFactory.create(cloud_config)
            
            logging.info("All connections initialized successfully")
            return True
            
        except Exception as e:
            logging.error(f"Failed to initialize connections: {e}")
            return False
    
    def discover_and_create_table(self):
        """
        One-time operation:
        1. Connect to HMI and discover schema
        2. Create Cloud SQL table if it doesn't exist
        """
        if self.schema_discovered:
            logging.info("Schema already discovered, skipping...")
            return True
        
        try:
            logging.info("Discovering HMI data schema...")
            
            # Connect to HMI
            if not self.hmi_connector.connect():
                logging.error("Failed to connect to HMI")
                return False
            
            # Discover schema
            schema = self.hmi_connector.discover_schema()
            logging.info(f"Discovered schema with {len(schema)} columns: {list(schema.keys())}")
            
            # Create table if doesn't exist
            timestamp_col = self.config.get('processing', {}).get('timestamp_column', 'collection_timestamp')
            success = self.cloud_db.create_table_from_schema(schema, timestamp_col)
            
            if success:
                self.schema_discovered = True
                logging.info("Table creation check completed")
                return True
            else:
                logging.error("Failed to create table")
                return False
                
        except Exception as e:
            logging.error(f"Error in schema discovery: {e}")
            return False
        finally:
            # Disconnect from HMI after discovery
            if self.hmi_connector:
                self.hmi_connector.disconnect()
    
    def collect_and_push_data(self):
        """
        Main data collection job:
        1. Read data from HMI
        2. Process data
        3. Push to Cloud SQL
        """
        try:
            logging.info("=" * 80)
            logging.info(f"Starting daily data collection at {datetime.now()}")
            logging.info("=" * 80)
            
            # Connect to HMI
            logging.info("Connecting to HMI...")
            if not self.hmi_connector.connect():
                logging.error("Failed to connect to HMI")
                return False
            
            # Read data
            logging.info("Reading data from HMI...")
            df = self.hmi_connector.read_data()
            
            if df.empty:
                logging.warning("No data received from HMI")
                return False
            
            logging.info(f"Retrieved {len(df)} rows with {len(df.columns)} columns")
            
            # Process data
            logging.info("Processing data...")
            df_processed = self.process_data(df)
            
            # Validate data
            if not self.cloud_db.validate_data(df_processed):
                logging.error("Data validation failed")
                return False
            
            # Push to Cloud SQL
            logging.info("Pushing data to Cloud SQL...")
            processing_config = self.config.get('processing', {})
            add_timestamp = processing_config.get('add_timestamp', True)
            timestamp_col = processing_config.get('timestamp_column', 'collection_timestamp')
            
            success = self.cloud_db.insert_data(df_processed, add_timestamp, timestamp_col)
            
            if success:
                logging.info(f"✓ Daily data collection completed successfully")
                logging.info(f"  - Rows inserted: {len(df_processed)}")
                logging.info(f"  - Columns: {len(df_processed.columns)}")
                logging.info(f"  - Timestamp: {datetime.now()}")
                return True
            else:
                logging.error("Failed to insert data into Cloud SQL")
                return False
                
        except Exception as e:
            logging.error(f"Error in data collection: {e}", exc_info=True)
            return False
            
        finally:
            # Always disconnect from HMI
            if self.hmi_connector:
                self.hmi_connector.disconnect()
    
    def process_data(self, df: pd.DataFrame) -> pd.DataFrame:
        """Process and clean data"""
        processing_config = self.config.get('processing', {})
        
        # Handle null values
        fill_null = processing_config.get('fill_null_with')
        if fill_null is not None:
            df = df.fillna(fill_null)
        
        # Remove duplicates
        df = self.cloud_db.handle_duplicates(df)
        
        # Skip invalid rows if configured
        skip_invalid = processing_config.get('skip_invalid_rows', False)
        if skip_invalid:
            df = df.dropna()
        
        return df
    
    def run_once(self):
        """Run data collection once (for testing or manual execution)"""
        if not self.initialize_connections():
            logging.error("Failed to initialize connections")
            return False
        
        if not self.discover_and_create_table():
            logging.error("Failed to discover schema or create table")
            return False
        
        success = self.collect_and_push_data()
        
        # Cleanup
        if self.cloud_db:
            self.cloud_db.disconnect()
        
        return success
    
    def run_scheduled(self):
        """Run on schedule (daily at specified time)"""
        schedule_config = self.config.get('schedule', {})
        collection_time = schedule_config.get('collection_time', '02:00')
        
        # Initialize connections (one-time)
        if not self.initialize_connections():
            logging.error("Failed to initialize connections")
            sys.exit(1)
        
        # Discover schema and create table (one-time)
        if not self.discover_and_create_table():
            logging.error("Failed to discover schema or create table")
            sys.exit(1)
        
        # Schedule daily collection
        schedule.every().day.at(collection_time).do(self.collect_and_push_data)
        
        logging.info(f"Scheduled daily data collection at {collection_time}")
        logging.info("Collector is running. Press Ctrl+C to stop.")
        
        # Keep running
        try:
            while True:
                schedule.run_pending()
                time.sleep(60)  # Check every minute
        except KeyboardInterrupt:
            logging.info("Collector stopped by user")
        finally:
            if self.cloud_db:
                self.cloud_db.disconnect()


def main():
    """Main entry point"""
    import argparse
    
    parser = argparse.ArgumentParser(description='HMI Daily Data Collector')
    parser.add_argument(
        '--config',
        default='config.yaml',
        help='Path to configuration file (default: config.yaml)'
    )
    parser.add_argument(
        '--mode',
        choices=['once', 'scheduled'],
        default='scheduled',
        help='Run mode: once (single collection) or scheduled (daily at specified time)'
    )
    
    args = parser.parse_args()
    
    # Create collector
    collector = HMIDataCollector(config_path=args.config)
    
    # Run based on mode
    if args.mode == 'once':
        logging.info("Running in ONCE mode (single collection)")
        success = collector.run_once()
        sys.exit(0 if success else 1)
    else:
        logging.info("Running in SCHEDULED mode (daily collection)")
        collector.run_scheduled()


if __name__ == '__main__':
    main()