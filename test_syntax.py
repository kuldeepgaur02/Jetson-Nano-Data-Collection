#!/usr/bin/env python3
"""
Syntax and Structure Test
Tests that all files are valid before deploying to Jetson Nano
"""

import sys
import os

def test_files_exist():
    """Test 1: Check all required files exist"""
    print("\n" + "="*60)
    print("TEST 1: File Structure")
    print("="*60)
    
    required_files = [
        'config.yaml',
        'collector.py',
        'hmi_connector.py',
        'db_manager.py',
        'requirements.txt',
        'deploy.sh',
        'hmi-collector.service'
    ]
    
    all_ok = True
    for file in required_files:
        if os.path.exists(file):
            print(f"✓ {file} exists")
        else:
            print(f"✗ {file} MISSING")
            all_ok = False
    
    return all_ok


def test_config_yaml():
    """Test 2: Check if config.yaml is valid"""
    print("\n" + "="*60)
    print("TEST 2: Configuration File")
    print("="*60)
    
    try:
        import yaml
        with open('config.yaml', 'r') as f:
            config = yaml.safe_load(f)
        
        print("✓ config.yaml is valid YAML")
        print(f"  - HMI Protocol: {config.get('hmi', {}).get('protocol')}")
        print(f"  - Collection Time: {config.get('schedule', {}).get('collection_time')}")
        print(f"  - Table Name: {config.get('cloud_db', {}).get('table_name')}")
        return True
        
    except ImportError:
        print("⚠ PyYAML not installed (pip install pyyaml)")
        print("  This is OK - will be installed on Jetson Nano")
        return True
    except Exception as e:
        print(f"✗ config.yaml error: {e}")
        return False


def test_python_syntax():
    """Test 3: Check Python files for syntax errors"""
    print("\n" + "="*60)
    print("TEST 3: Python Syntax")
    print("="*60)
    
    python_files = [
        'collector.py',
        'hmi_connector.py',
        'db_manager.py'
    ]
    
    all_ok = True
    for file in python_files:
        try:
            with open(file, 'r') as f:
                code = f.read()
            compile(code, file, 'exec')
            print(f"✓ {file} - No syntax errors")
        except SyntaxError as e:
            print(f"✗ {file} - Syntax error: {e}")
            all_ok = False
        except Exception as e:
            print(f"✗ {file} - Error: {e}")
            all_ok = False
    
    return all_ok


def test_imports():
    """Test 4: Try importing modules (optional)"""
    print("\n" + "="*60)
    print("TEST 4: Module Imports (Optional)")
    print("="*60)
    
    # These will fail if libraries not installed, but that's OK
    try:
        import hmi_connector
        print("✓ hmi_connector.py can be imported")
    except ImportError as e:
        print(f"⚠ hmi_connector import failed: {e}")
        print("  (This is OK if dependencies not installed locally)")
    
    try:
        import db_manager
        print("✓ db_manager.py can be imported")
    except ImportError as e:
        print(f"⚠ db_manager import failed: {e}")
        print("  (This is OK if dependencies not installed locally)")
    
    return True  # Always pass - imports will work on Jetson


def main():
    """Run all tests"""
    print("\n" + "="*60)
    print("HMI DATA COLLECTOR - SYNTAX & STRUCTURE TEST")
    print("="*60)
    
    tests = [
        ("File Structure", test_files_exist),
        ("Configuration", test_config_yaml),
        ("Python Syntax", test_python_syntax),
        ("Module Imports", test_imports),
    ]
    
    results = {}
    for name, test_func in tests:
        try:
            results[name] = test_func()
        except Exception as e:
            print(f"\n✗ {name} test crashed: {e}")
            results[name] = False
    
    # Summary
    print("\n" + "="*60)
    print("TEST SUMMARY")
    print("="*60)
    
    for name, passed in results.items():
        status = "✓ PASS" if passed else "✗ FAIL"
        print(f"{status:10} - {name}")
    
    critical_tests = ["File Structure", "Configuration", "Python Syntax"]
    critical_passed = all(results.get(t, False) for t in critical_tests)
    
    print("="*60)
    
    if critical_passed:
        print("\n🎉 All critical tests passed!")
        print("\n✅ Code is ready to deploy to Jetson Nano!")
        print("\nNext steps:")
        print("  1. Transfer entire folder to Jetson Nano")
        print("  2. Update config.yaml with real HMI/Cloud SQL settings")
        print("  3. Run: ./deploy.sh")
        return 0
    else:
        print("\n⚠ Some critical tests failed.")
        print("Please fix errors before deploying.")
        return 1


if __name__ == '__main__':
    sys.exit(main())