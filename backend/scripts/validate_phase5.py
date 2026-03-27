#!/usr/bin/env python3
"""
Phase 5 Validation: Basic Resource Discovery Logic Test
"""
import json
import sys
import os

# Add the backend directory to Python path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

def test_imports():
    """Test that all required modules can be imported"""
    print("Testing imports...")

    try:
        import boto3
        print("✅ boto3 imported successfully")
    except ImportError as e:
        print(f"❌ boto3 import failed: {e}")
        return False

    try:
        from azure.identity import ClientSecretCredential
        from azure.mgmt.compute import ComputeManagementClient
        print("✅ Azure SDKs imported successfully")
    except ImportError as e:
        print(f"❌ Azure SDKs import failed: {e}")
        return False

    try:
        from google.cloud import compute_v1, storage
        print("✅ GCP SDKs imported successfully")
    except ImportError as e:
        print(f"❌ GCP SDKs import failed: {e}")
        return False

    try:
        from oci import config, core, identity, object_storage
        print("✅ OCI SDKs imported successfully")
    except ImportError as e:
        print(f"❌ OCI SDKs import failed: {e}")
        return False

    return True

def test_resource_service_structure():
    """Test that the resource service has the expected methods"""
    print("Testing ResourceService structure...")

    try:
        from app.services.resource_service import ResourceService
        service = ResourceService()

        # Check that the methods exist
        assert hasattr(service, 'discover_resources'), "discover_resources method missing"
        assert hasattr(service, '_discover_aws_resources'), "_discover_aws_resources method missing"
        assert hasattr(service, '_discover_azure_resources'), "_discover_azure_resources method missing"
        assert hasattr(service, '_discover_gcp_resources'), "_discover_gcp_resources method missing"
        assert hasattr(service, '_discover_oci_resources'), "_discover_oci_resources method missing"
        assert hasattr(service, 'list_resources'), "list_resources method missing"

        print("✅ ResourceService structure is correct")
        return True

    except Exception as e:
        print(f"❌ ResourceService structure test failed: {e}")
        return False

def test_schemas():
    """Test that the schemas are properly defined"""
    print("Testing schemas...")

    try:
        from app.schemas.resource import ResourceResponse, ResourceListResponse
        print("✅ Resource schemas imported successfully")
        return True
    except Exception as e:
        print(f"❌ Schema import failed: {e}")
        return False

def test_api_endpoints():
    """Test that API endpoints are defined"""
    print("Testing API endpoints...")

    try:
        from app.api.v1.endpoints.resources import router

        # Check that the router has the expected routes
        routes = [route.path for route in router.routes]
        assert '/cloud-accounts/{cloud_account_id}/discover' in routes, "Discovery endpoint missing"
        assert '/resources' in routes, "List resources endpoint missing"

        print("✅ API endpoints are properly defined")
        return True

    except Exception as e:
        print(f"❌ API endpoint test failed: {e}")
        return False

def main():
    """Run all validations"""
    print("🚀 Phase 5: Resource Discovery Engine Validation")
    print("=" * 50)

    tests = [
        test_imports,
        test_resource_service_structure,
        test_schemas,
        test_api_endpoints,
    ]

    passed = 0
    total = len(tests)

    for test in tests:
        if test():
            passed += 1
        print()

    print("=" * 50)
    print(f"Validation Results: {passed}/{total} tests passed")

    if passed == total:
        print("🎉 All validations passed! Resource Discovery Engine is ready.")
        print()
        print("Next steps:")
        print("1. Configure cloud provider credentials in the database")
        print("2. Test resource discovery with real cloud accounts")
        print("3. Verify resources appear in the API responses")
        return 0
    else:
        print("❌ Some validations failed. Please check the errors above.")
        return 1

if __name__ == "__main__":
    sys.exit(main())