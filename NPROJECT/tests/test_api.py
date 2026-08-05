"""
🧪 Integration Tests за Flask API endpoints
"""
import json
import pytest
from unittest.mock import MagicMock, patch

import app as app_module
from app import app


@pytest.fixture
def client():
    """Flask test client с чист кеш преди всеки тест"""
    app.config['TESTING'] = True
    app_module._predictions_cache['data'] = None
    app_module._predictions_cache['timestamp'] = None
    with app.test_client() as client:
        yield client


class TestAPIEndpoints:
    def test_home_page(self, client):
        response = client.get('/')
        assert response.status_code == 200

    def test_get_predictions_without_api_key(self, client):
        """Без API ключ endpoint-ът връща ясна грешка, не пада"""
        with patch.object(app_module, 'API_KEY', None):
            response = client.get('/api/predictions')
        assert response.status_code == 400
        data = json.loads(response.data)
        assert data['success'] is False

    def test_get_predictions_success(self, client):
        mock_predictor = MagicMock()
        mock_predictor.get_today_predictions.return_value = [{
            'home_team': 'Team A',
            'away_team': 'Team B',
            'prediction': {'bet': '1', 'confidence': 65},
        }]
        with patch.object(app_module, 'API_KEY', 'test_key'), \
             patch.object(app_module, 'predictor', mock_predictor), \
             patch.object(app_module, 'db', None), \
             patch.object(app_module, '_update_predictions_cache'):
            response = client.get('/api/predictions')

        assert response.status_code == 200
        data = json.loads(response.data)
        assert data['success'] is True
        assert len(data['predictions']) == 1

    def test_get_predictions_no_predictor(self, client):
        """С ключ, но без инициализиран predictor -> 500 с ясно съобщение"""
        with patch.object(app_module, 'API_KEY', 'test_key'), \
             patch.object(app_module, 'predictor', None), \
             patch.object(app_module, 'db', None):
            response = client.get('/api/predictions')
        assert response.status_code == 500
        assert json.loads(response.data)['success'] is False

    def test_get_stats_without_predictor(self, client):
        """Без predictor /api/stats връща 503, не гърми с AttributeError"""
        with patch.object(app_module, 'predictor', None):
            response = client.get('/api/stats')
        assert response.status_code == 503

    def test_get_stats_with_predictor(self, client):
        mock_predictor = MagicMock()
        mock_predictor.get_stats.return_value = {
            'total_teams': 2, 'avg_elo': 1500.0,
            'api_key_configured': True, 'system_status': 'operational',
        }
        with patch.object(app_module, 'predictor', mock_predictor):
            response = client.get('/api/stats')
        assert response.status_code == 200
        data = json.loads(response.data)
        assert data['api_key_configured'] is True
        assert 'cache_valid' in data

    def test_get_database_stats_disconnected(self, client):
        with patch.object(app_module, 'db', None):
            response = client.get('/api/database/stats')
        assert response.status_code == 503

    def test_export_csv_without_key(self, client):
        with patch.object(app_module, 'API_KEY', None), \
             patch.object(app_module, 'predictor', None), \
             patch.object(app_module, 'db', None):
            response = client.get('/api/export/csv')
        assert response.status_code == 400

    def test_high_confidence_predictions(self, client):
        mock_predictor = MagicMock()
        mock_predictor.get_today_predictions.return_value = [
            {'prediction': {'bet': '1', 'confidence': 70}},
            {'prediction': {'bet': 'X', 'confidence': 40}},
        ]
        with patch.object(app_module, 'API_KEY', 'test_key'), \
             patch.object(app_module, 'predictor', mock_predictor), \
             patch.object(app_module, 'db', None), \
             patch.object(app_module, '_update_predictions_cache'):
            response = client.get('/api/high-confidence')
        assert response.status_code == 200
        data = json.loads(response.data)
        assert data['total'] == 1

    def test_accuracy_without_db(self, client):
        with patch.object(app_module, 'db', None):
            response = client.get('/api/accuracy')
        assert response.status_code == 503

    def test_refresh_cache(self, client):
        with patch.object(app_module, 'db', None):
            response = client.get('/api/refresh')
        assert response.status_code == 200
        assert app_module._predictions_cache['data'] is None

    def test_404_handler_json_for_api(self, client):
        response = client.get('/api/nonexistent-endpoint')
        assert response.status_code == 404
        assert json.loads(response.data)['success'] is False

    def test_404_handler_html(self, client):
        response = client.get('/nonexistent-page')
        assert response.status_code == 404


class TestFilters:
    def test_high_confidence_filter(self):
        from utils import get_high_confidence_predictions

        predictions = [
            {'prediction': {'confidence': 70}},
            {'prediction': {'confidence': 50}},
            {'prediction': {'confidence': 80}},
        ]
        assert len(get_high_confidence_predictions(predictions)) == 2

    def test_csv_export(self):
        from utils import export_predictions_to_csv

        predictions = [{
            'time': '15:00',
            'league': 'Premier League',
            'home_team': 'Team A',
            'away_team': 'Team B',
            'home_elo': 1600,
            'away_elo': 1550,
            'probabilities': {'1': 55, 'X': 25, '2': 20},
            'prediction': {'bet': '1', 'confidence': 65},
            'over_25': 60,
            'expected_goals': 2.5,
            'expected_yellow_cards': 3.5,
            'expected_corners': 9.5,
            'home_form': 'WWDWL',
            'away_form': 'LDWLL',
        }]

        csv_data = export_predictions_to_csv(predictions)
        assert 'Team A' in csv_data and 'Team B' in csv_data


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
