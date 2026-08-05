"""
🧪 Unit Tests за SmartPredictor
"""
import pytest
import requests
from unittest.mock import Mock, patch

from predictor import SmartPredictor


def make_predictor() -> SmartPredictor:
    return SmartPredictor(api_key="valid_key_12345")


def make_fixture(fixture_id=1001, home_id=1, away_id=2, league_id=39,
                 home_goals=None, away_goals=None, status="NS"):
    """Помощна функция: реалистична фикстура като от api-sports"""
    return {
        "fixture": {
            "id": fixture_id,
            "timestamp": 1754400000,
            "status": {"short": status},
        },
        "league": {"id": league_id, "name": "Premier League", "country": "England"},
        "teams": {
            "home": {"id": home_id, "name": "Team A"},
            "away": {"id": away_id, "name": "Team B"},
        },
        "goals": {"home": home_goals, "away": away_goals},
    }


class TestInitialization:
    def test_initialization_with_valid_api_key(self):
        predictor = make_predictor()
        assert predictor.api_key == "valid_key_12345"
        assert predictor.INITIAL_ELO == 1500

    def test_initialization_with_empty_api_key(self):
        with pytest.raises(ValueError, match="API ключът трябва да е непразна строка"):
            SmartPredictor(api_key="")

    def test_initialization_with_short_api_key(self):
        with pytest.raises(ValueError, match="API ключът има неправилната дължина"):
            SmartPredictor(api_key="short")

    def test_initialization_with_none_api_key(self):
        with pytest.raises(ValueError):
            SmartPredictor(api_key=None)


class TestElo:
    def test_calculate_elo_home_win(self):
        """При домакинска победа домакинът качва, гостът сваля рейтинг"""
        predictor = make_predictor()
        predictor.elo_ratings[1] = 1500.0
        predictor.elo_ratings[2] = 1500.0

        home_elo, away_elo = predictor._calculate_elo(1, 2, home_score=2, away_score=0)

        assert home_elo > 1500
        assert away_elo < 1500
        # Нулева сума: колкото единият качи, толкова другият сваля
        assert home_elo + away_elo == pytest.approx(3000)

    def test_calculate_elo_draw_favors_underdog(self):
        """При равенство по-силният губи точки, по-слабият печели"""
        predictor = make_predictor()
        predictor.elo_ratings[1] = 1600.0
        predictor.elo_ratings[2] = 1400.0

        home_elo, away_elo = predictor._calculate_elo(1, 2, home_score=1, away_score=1)

        assert home_elo < 1600
        assert away_elo > 1400

    def test_bootstrap_elo_no_double_counting(self):
        """Един и същи мач не бива да променя рейтингите два пъти"""
        predictor = make_predictor()
        finished = make_fixture(fixture_id=555, home_goals=3, away_goals=1, status="FT")

        with patch.object(predictor, "_get_last_fixtures", return_value=[finished]):
            predictor._bootstrap_elo(1)
            after_first = dict(predictor.elo_ratings)
            predictor._bootstrap_elo(2)  # същият мач, от гледната точка на госта

        assert predictor.elo_ratings == after_first
        assert predictor.elo_ratings[1] > 1500


class TestForm:
    def test_parse_form_valid(self):
        assert SmartPredictor._parse_form("WWDLW") == 3 + 3 + 1 + 0 + 3

    def test_parse_form_empty(self):
        assert SmartPredictor._parse_form("") == 0

    def test_parse_form_invalid_characters(self):
        assert SmartPredictor._parse_form("WWXYZ") == 6  # броят се само W/D/L

    def test_get_form_score_average(self):
        predictor = make_predictor()
        assert predictor._get_form_score("WWDWL") == pytest.approx(2.0)
        assert predictor._get_form_score("LLLLL") == 0.0
        assert predictor._get_form_score("") == 1.5  # неутрално при липса на данни

    def test_get_team_form_from_cached_fixtures(self):
        """Формата се извлича от общия кеш без нови API заявки"""
        predictor = make_predictor()
        fixtures = [  # API връща най-новите първи
            make_fixture(3, home_id=1, away_id=9, home_goals=2, away_goals=0, status="FT"),
            make_fixture(2, home_id=8, away_id=1, home_goals=1, away_goals=1, status="FT"),
            make_fixture(1, home_id=1, away_id=7, home_goals=0, away_goals=2, status="FT"),
        ]
        with patch.object(predictor, "_get_last_fixtures", return_value=fixtures):
            form = predictor._get_team_form(1, league_id=39)

        assert form == "LDW"  # хронологично: загуба, равен, победа


class TestApiRequests:
    @patch("predictor.requests.Session.get")
    def test_request_success(self, mock_get):
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"response": [{"fixture": {"id": 1}}]}
        mock_get.return_value = mock_response

        predictor = make_predictor()
        result = predictor._request("fixtures", {"date": "2026-08-05"})

        assert result == {"response": [{"fixture": {"id": 1}}]}
        assert mock_get.called

    @patch("predictor.requests.Session.get")
    def test_request_timeout(self, mock_get):
        mock_get.side_effect = requests.exceptions.Timeout("Connection timeout")

        predictor = make_predictor()
        assert predictor._request("fixtures", {}) is None

    @patch("predictor.requests.Session.get")
    def test_request_http_error(self, mock_get):
        mock_response = Mock()
        mock_response.status_code = 500
        mock_response.text = "Server Error"
        mock_get.return_value = mock_response

        predictor = make_predictor()
        assert predictor._request("fixtures", {}) is None


class TestAnalysis:
    def _analyze(self, predictor):
        fixture = make_fixture()
        home_stats = {"form": "WWWWW", "goals_avg": 2.0,
                      "yellow_cards_avg": 2.0, "corners_avg": 5.0}
        away_stats = {"form": "LLLLL", "goals_avg": 0.5,
                      "yellow_cards_avg": 3.0, "corners_avg": 3.0}
        return predictor._analyze_match(fixture, home_stats, away_stats)

    def test_analyze_match_structure(self):
        predictor = make_predictor()
        result = self._analyze(predictor)

        assert result is not None
        for key in ("probabilities", "prediction", "kickoff", "time",
                    "expected_goals", "over_25"):
            assert key in result

    def test_probabilities_sum_to_100(self):
        """След нормализацията 1 + X + 2 трябва да е точно 100%"""
        predictor = make_predictor()
        result = self._analyze(predictor)
        probs = result["probabilities"]
        assert sum(probs.values()) == pytest.approx(100, abs=0.2)
        assert all(p > 0 for p in probs.values())

    def test_better_form_and_elo_wins(self):
        """По-висок ELO + по-добра форма => по-висока вероятност за домакина"""
        predictor = make_predictor()
        predictor.elo_ratings[1] = 1650.0
        predictor.elo_ratings[2] = 1450.0
        result = self._analyze(predictor)
        assert result["probabilities"]["1"] > result["probabilities"]["2"]
        assert result["prediction"]["bet"] == "1"


class TestMisc:
    def test_get_stats(self):
        predictor = make_predictor()
        predictor.elo_ratings[1] = 1600.0
        predictor.elo_ratings[2] = 1400.0

        stats = predictor.get_stats()

        assert stats["total_teams"] == 2
        assert stats["avg_elo"] == 1500.0
        assert stats["api_key_configured"] is True
        assert stats["system_status"] == "operational"

    def test_league_averages(self):
        predictor = make_predictor()

        cards, corners, goals = predictor._get_league_averages(39)
        assert cards > 0 and corners > 0 and goals > 0

        cards, corners, goals = predictor._get_league_averages(99999)
        assert (cards, corners, goals) == (1.8, 4.2, 2.5)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
