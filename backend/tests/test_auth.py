"""
Authentication endpoint tests
"""
import pytest
from httpx import AsyncClient


class TestAuthEndpoints:
    """Test authentication endpoints"""
    
    @pytest.mark.asyncio
    async def test_health_check(self, client: AsyncClient):
        """Test health check endpoint"""
        response = await client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert "version" in data
    
    @pytest.mark.asyncio
    async def test_root_endpoint(self, client: AsyncClient):
        """Test root endpoint"""
        response = await client.get("/")
        assert response.status_code == 200
        data = response.json()
        assert "message" in data
        assert "docs" in data
    
    @pytest.mark.asyncio
    async def test_api_info(self, client: AsyncClient):
        """Test API info endpoint"""
        response = await client.get("/api/v1")
        assert response.status_code == 200
        data = response.json()
        assert "endpoints" in data
        assert "compliance" in data
    
    # TODO: Add more auth tests once database is configured
    # @pytest.mark.asyncio
    # async def test_register_user(self, client: AsyncClient, sample_user_data):
    #     """Test user registration"""
    #     response = await client.post("/api/v1/auth/register", json=sample_user_data)
    #     assert response.status_code == 201
    #     data = response.json()
    #     assert data["phone"] == sample_user_data["phone"]
    
    # @pytest.mark.asyncio
    # async def test_login_user(self, client: AsyncClient, sample_user_data):
    #     """Test user login"""
    #     # First register
    #     await client.post("/api/v1/auth/register", json=sample_user_data)
    #     
    #     # Then login
    #     response = await client.post(
    #         "/api/v1/auth/login",
    #         data={
    #             "username": sample_user_data["phone"],
    #             "password": sample_user_data["password"]
    #         }
    #     )
    #     assert response.status_code == 200
    #     data = response.json()
    #     assert "access_token" in data
    #     assert "refresh_token" in data
