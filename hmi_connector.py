"""
HMI Connector - Supports Modbus TCP, OPC UA, and SQL protocols
Dynamically discovers data structure from HMI
"""

import logging
from typing import Dict, List, Any, Optional
import pandas as pd
from datetime import datetime

logger = logging.getLogger(__name__)


class HMIConnector:
    """Base class for HMI connections"""
    
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.protocol = config.get('protocol', 'modbus_tcp')
        self.connection = None
        
    def connect(self):
        """Establish connection to HMI"""
        raise NotImplementedError
        
    def disconnect(self):
        """Close connection"""
        raise NotImplementedError
        
    def read_data(self) -> pd.DataFrame:
        """Read data from HMI and return as DataFrame"""
        raise NotImplementedError
        
    def discover_schema(self) -> Dict[str, str]:
        """Auto-discover column names and data types"""
        raise NotImplementedError


class ModbusTCPConnector(HMIConnector):
    """Modbus TCP Protocol Connector"""
    
    def __init__(self, config: Dict[str, Any]):
        super().__init__(config)
        self.modbus_config = config.get('modbus', {})
        
    def connect(self):
        """Connect to Modbus TCP server"""
        try:
            from pyModbusTCP.client import ModbusClient
            
            host = self.modbus_config.get('host')
            port = self.modbus_config.get('port', 502)
            
            self.connection = ModbusClient(host=host, port=port, timeout=10)
            
            if self.connection.open():
                logger.info(f"Connected to Modbus TCP server at {host}:{port}")
                return True
            else:
                logger.error("Failed to connect to Modbus TCP server")
                return False
                
        except ImportError:
            logger.error("pyModbusTCP not installed. Install: pip install pyModbusTCP")
            return False
        except Exception as e:
            logger.error(f"Modbus connection error: {e}")
            return False
            
    def disconnect(self):
        """Disconnect from Modbus server"""
        if self.connection:
            self.connection.close()
            logger.info("Disconnected from Modbus TCP server")
            
    def read_data(self) -> pd.DataFrame:
        """Read holding registers from Modbus"""
        try:
            if not self.connection or not self.connection.is_open:
                if not self.connect():
                    return pd.DataFrame()
            
            start_reg = self.modbus_config.get('start_register', 0)
            reg_count = self.modbus_config.get('register_count', 100)
            unit_id = self.modbus_config.get('unit_id', 1)
            
            # Read holding registers
            registers = self.connection.read_holding_registers(start_reg, reg_count)
            
            if registers is None:
                logger.error("Failed to read Modbus registers")
                return pd.DataFrame()
            
            # Convert to DataFrame with dynamic column names
            data = {}
            for i, value in enumerate(registers):
                if value is not None and value != 0:  # Skip empty registers
                    data[f'register_{start_reg + i}'] = [value]
            
            df = pd.DataFrame(data)
            logger.info(f"Read {len(df.columns)} registers from Modbus")
            return df
            
        except Exception as e:
            logger.error(f"Error reading Modbus data: {e}")
            return pd.DataFrame()
    
    def discover_schema(self) -> Dict[str, str]:
        """Discover register schema"""
        df = self.read_data()
        schema = {}
        for col in df.columns:
            # Determine data type
            if df[col].dtype in ['int64', 'int32']:
                schema[col] = 'INTEGER'
            elif df[col].dtype in ['float64', 'float32']:
                schema[col] = 'FLOAT'
            else:
                schema[col] = 'VARCHAR(255)'
        return schema


class OPCUAConnector(HMIConnector):
    """OPC UA Protocol Connector"""
    
    def __init__(self, config: Dict[str, Any]):
        super().__init__(config)
        self.opcua_config = config.get('opcua', {})
        
    def connect(self):
        """Connect to OPC UA server"""
        try:
            from opcua import Client
            
            endpoint = self.opcua_config.get('endpoint')
            username = self.opcua_config.get('username')
            password = self.opcua_config.get('password')
            
            self.connection = Client(endpoint)
            
            if username and password:
                self.connection.set_user(username)
                self.connection.set_password(password)
            
            self.connection.connect()
            logger.info(f"Connected to OPC UA server at {endpoint}")
            return True
            
        except ImportError:
            logger.error("opcua library not installed. Install: pip install opcua")
            return False
        except Exception as e:
            logger.error(f"OPC UA connection error: {e}")
            return False
            
    def disconnect(self):
        """Disconnect from OPC UA server"""
        if self.connection:
            self.connection.disconnect()
            logger.info("Disconnected from OPC UA server")
            
    def read_data(self) -> pd.DataFrame:
        """Read variables from OPC UA"""
        try:
            if not self.connection:
                if not self.connect():
                    return pd.DataFrame()
            
            # Get root node
            root = self.connection.get_root_node()
            
            # Browse and read all variables (simplified)
            data = {}
            objects = root.get_child(["0:Objects"])
            
            # Recursively read variables (limit depth for performance)
            self._read_nodes_recursive(objects, data, depth=0, max_depth=3)
            
            df = pd.DataFrame([data])
            logger.info(f"Read {len(df.columns)} variables from OPC UA")
            return df
            
        except Exception as e:
            logger.error(f"Error reading OPC UA data: {e}")
            return pd.DataFrame()
    
    def _read_nodes_recursive(self, node, data: Dict, depth: int, max_depth: int):
        """Recursively read OPC UA nodes"""
        if depth >= max_depth:
            return
            
        try:
            for child in node.get_children():
                try:
                    # Try to read value
                    value = child.get_value()
                    browse_name = child.get_browse_name().Name
                    data[browse_name] = value
                except:
                    # If not a variable, recurse
                    self._read_nodes_recursive(child, data, depth + 1, max_depth)
        except:
            pass
    
    def discover_schema(self) -> Dict[str, str]:
        """Discover OPC UA variable schema"""
        df = self.read_data()
        schema = {}
        for col in df.columns:
            if df[col].dtype in ['int64', 'int32']:
                schema[col] = 'INTEGER'
            elif df[col].dtype in ['float64', 'float32']:
                schema[col] = 'FLOAT'
            elif df[col].dtype == 'bool':
                schema[col] = 'BOOLEAN'
            else:
                schema[col] = 'VARCHAR(255)'
        return schema


class SQLConnector(HMIConnector):
    """SQL Database Connector for HMI"""
    
    def __init__(self, config: Dict[str, Any]):
        super().__init__(config)
        self.sql_config = config.get('sql', {})
        
    def connect(self):
        """Connect to SQL database"""
        try:
            import sqlalchemy
            
            db_type = self.sql_config.get('type', 'mysql')
            host = self.sql_config.get('host')
            port = self.sql_config.get('port', 3306)
            database = self.sql_config.get('database')
            username = self.sql_config.get('username')
            password = self.sql_config.get('password')
            
            # Create connection string
            if db_type == 'mysql':
                conn_str = f"mysql+pymysql://{username}:{password}@{host}:{port}/{database}"
            elif db_type == 'postgresql':
                conn_str = f"postgresql://{username}:{password}@{host}:{port}/{database}"
            elif db_type == 'mssql':
                conn_str = f"mssql+pyodbc://{username}:{password}@{host}:{port}/{database}?driver=ODBC+Driver+17+for+SQL+Server"
            else:
                logger.error(f"Unsupported database type: {db_type}")
                return False
            
            self.connection = sqlalchemy.create_engine(conn_str)
            
            # Test connection
            with self.connection.connect() as conn:
                conn.execute(sqlalchemy.text("SELECT 1"))
            
            logger.info(f"Connected to {db_type} database at {host}:{port}")
            return True
            
        except Exception as e:
            logger.error(f"SQL connection error: {e}")
            return False
            
    def disconnect(self):
        """Disconnect from SQL database"""
        if self.connection:
            self.connection.dispose()
            logger.info("Disconnected from SQL database")
            
    def read_data(self) -> pd.DataFrame:
        """Read data from SQL database"""
        try:
            if not self.connection:
                if not self.connect():
                    return pd.DataFrame()
            
            query = self.sql_config.get('query', 'SELECT * FROM machine_data LIMIT 1000')
            
            # Replace date placeholder if present
            query = query.replace('{date}', datetime.now().strftime('%Y-%m-%d'))
            
            df = pd.read_sql(query, self.connection)
            logger.info(f"Read {len(df)} rows with {len(df.columns)} columns from SQL")
            return df
            
        except Exception as e:
            logger.error(f"Error reading SQL data: {e}")
            return pd.DataFrame()
    
    def discover_schema(self) -> Dict[str, str]:
        """Discover SQL table schema"""
        df = self.read_data()
        schema = {}
        for col in df.columns:
            if df[col].dtype in ['int64', 'int32']:
                schema[col] = 'INTEGER'
            elif df[col].dtype in ['float64', 'float32']:
                schema[col] = 'FLOAT'
            elif df[col].dtype == 'bool':
                schema[col] = 'BOOLEAN'
            elif df[col].dtype == 'datetime64[ns]':
                schema[col] = 'DATETIME'
            else:
                schema[col] = 'VARCHAR(255)'
        return schema


def get_connector(config: Dict[str, Any]) -> HMIConnector:
    """Factory function to get appropriate connector"""
    protocol = config.get('protocol', 'modbus_tcp')
    
    if protocol == 'modbus_tcp':
        return ModbusTCPConnector(config)
    elif protocol == 'opcua':
        return OPCUAConnector(config)
    elif protocol == 'sql':
        return SQLConnector(config)
    else:
        raise ValueError(f"Unsupported protocol: {protocol}")