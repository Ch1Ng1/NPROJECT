"""
🧪 Unit Tests за Database модул (с mock-ната MySQL връзка)
"""
import pytest
import mysql.connector
from unittest.mock import MagicMock, patch

from database import DatabaseManager


def make_db(mock_connect):
    """Създава DatabaseManager с mock-ната връзка"""
    mock_conn = MagicMock()
    mock_conn.is_connected.return_value = True
    mock_connect.return_value = mock_conn
    db = DatabaseManager()
    return db, mock_conn


class TestDatabaseManager:
    @patch('database.mysql.connector.connect')
    def test_successful_connection(self, mock_connect):
        db, _ = make_db(mock_connect)
        assert db.connection is not None
        assert mock_connect.called

    @patch('database.mysql.connector.connect')
    def test_failed_connection(self, mock_connect):
        mock_connect.side_effect = mysql.connector.Error("Connection failed")
        db = DatabaseManager()
        assert db.connection is None

    @patch('database.mysql.connector.connect')
    def test_add_team_returns_id(self, mock_connect):
        db, mock_conn = make_db(mock_connect)
        write_cursor = MagicMock()
        read_cursor = MagicMock()
        read_cursor.fetchall.return_value = [{'team_id': 7}]
        mock_conn.cursor.side_effect = [write_cursor, read_cursor]

        team_id = db.add_team(api_id=541, name="Real Madrid", league="La Liga")

        assert team_id == 7
        assert write_cursor.execute.called
        assert mock_conn.commit.called

    @patch('database.mysql.connector.connect')
    def test_get_team(self, mock_connect):
        db, mock_conn = make_db(mock_connect)
        cursor = MagicMock()
        cursor.fetchall.return_value = [{'team_id': 1, 'name': 'Test Team'}]
        mock_conn.cursor.return_value = cursor

        team = db.get_team(1)

        assert team is not None
        assert team['name'] == 'Test Team'

    @patch('database.mysql.connector.connect')
    def test_execute_query_closes_cursor(self, mock_connect):
        """Курсорът трябва да се затваря дори при грешка (нямаше finally)"""
        db, mock_conn = make_db(mock_connect)
        cursor = MagicMock()
        cursor.execute.side_effect = mysql.connector.Error("bad query")
        mock_conn.cursor.return_value = cursor

        result = db._execute_query("SELECT 1")

        assert result is None
        assert cursor.close.called

    @patch('database.mysql.connector.connect')
    def test_insert_rollback_on_error(self, mock_connect):
        db, mock_conn = make_db(mock_connect)
        cursor = MagicMock()
        cursor.execute.side_effect = mysql.connector.Error("constraint")
        mock_conn.cursor.return_value = cursor

        ok = db._insert_update_delete("INSERT INTO teams VALUES (1)")

        assert ok is False
        assert mock_conn.rollback.called
        assert cursor.close.called

    @patch('database.mysql.connector.connect')
    def test_close_connection(self, mock_connect):
        db, mock_conn = make_db(mock_connect)
        db.close()
        assert mock_conn.close.called


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
