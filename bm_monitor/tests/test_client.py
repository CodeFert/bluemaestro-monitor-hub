import unittest
from unittest.mock import MagicMock, patch
from bm_monitor.client import BMClient

class TestBMClient(unittest.TestCase):
    def setUp(self):
        self.client = BMClient("https://api.test", "fake_key")

    @patch('bm_monitor.client.requests.Session.get')
    def test_get_devices(self, mock_get):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.ok = True
        mock_response.json.return_value = {
            "data": [
                {"id": "D1", "name": "Sensor1"},
                {"id": "D2", "name": "Sensor2"}
            ]
        }
        mock_get.return_value = mock_response

        devices = self.client.get_devices()
        self.assertEqual(len(devices), 2)
        self.assertEqual(devices[0]["name"], "Sensor1")

    @patch('bm_monitor.client.requests.Session.get')
    def test_get_readings_pagination(self, mock_get):
        mock_page1 = MagicMock()
        mock_page1.status_code = 200
        mock_page1.ok = True
        mock_page1.json.return_value = {
            "data": [{"id": 1}],
            "meta": {"has_more": True}
        }

        mock_page2 = MagicMock()
        mock_page2.status_code = 200
        mock_page2.ok = True
        mock_page2.json.return_value = {
            "data": [{"id": 2}],
            "meta": {"has_more": False}
        }
        
        # side_effect allows sequential responses
        mock_get.side_effect = [mock_page1, mock_page2]

        readings = self.client.get_readings("D1")
        self.assertEqual(len(readings), 2)
        self.assertEqual(readings[0]["id"], 1)
        self.assertEqual(readings[1]["id"], 2)
        self.assertEqual(mock_get.call_count, 2)

if __name__ == '__main__':
    unittest.main()
