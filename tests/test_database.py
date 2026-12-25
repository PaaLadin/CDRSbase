"""Run with: python -m unittest discover -s tests -v"""

import sys
import tempfile
import unittest
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1] / "app"
sys.path.insert(0, str(APP_DIR))

from database import Database, display_date, display_duration  # noqa: E402
from main import parse_date, parse_duration  # noqa: E402


class CatalogueDatabaseTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.db = Database(self.root / "База")
        self.person_1 = self.db.save_person("Иванов Иван", "Оператор съёмочной группы")
        self.person_2 = self.db.save_person("Петрова Анна", "Корреспондент")
        self.video_1 = self.db.save_video(
            {
                "shooting_date": parse_date("12.08.2026"),
                "title": "Пожар на складе",
                "address": "Брест, улица Ленина",
                "event": "Пожар",
                "duration_seconds": parse_duration("00:04:35"),
                "resolution": "VHS",
                "quality": "Хорошее",
                "storage_location": "Шкаф номер два, кассета стримера 12",
                "description": "Архивная съёмка, подробности в описании",
            },
            [self.person_1],
        )
        self.video_2 = self.db.save_video(
            {
                "shooting_date": parse_date("10.08.2026"),
                "title": "Перекрёсток",
                "address": "Брест, улица Московская",
                "event": "ДТП",
                "duration_seconds": parse_duration("01:15:00"),
                "resolution": "4K UHD",
                "quality": "Отличное",
                "storage_location": "D:\\Video\\2026\\08",
                "description": "Запись дорожного происшествия",
            },
            [self.person_1, self.person_2],
        )

    def tearDown(self):
        self.db.close()
        self.temp.cleanup()

    def test_sorting_sorts_whole_rows_by_date_and_duration(self):
        date_desc = [r["id"] for r in self.db.list_videos(sort_key="date", descending=True)]
        date_asc = [r["id"] for r in self.db.list_videos(sort_key="date", descending=False)]
        duration_desc = [r["id"] for r in self.db.list_videos(sort_key="duration", descending=True)]
        self.assertEqual(date_desc, [self.video_1, self.video_2])
        self.assertEqual(date_asc, [self.video_2, self.video_1])
        self.assertEqual(duration_desc, [self.video_2, self.video_1])

    def test_wildcard_filters(self):
        self.assertEqual(len(self.db.list_videos({"date": "*.08.2026"})), 2)
        self.assertEqual(len(self.db.list_videos({"address": "Брест*"})), 2)
        self.assertEqual(len(self.db.list_videos({"address": "*стримера 12"})), 1)
        self.assertEqual(len(self.db.list_videos({"person": "*АННА*"})), 1)
        self.assertEqual(len(self.db.list_videos({"title": "*ДТП*"})), 1)
        self.assertEqual(len(self.db.list_videos({"title": "*дорожного происшествия*"})), 1)

    def test_people_are_many_to_many_and_can_be_deleted_without_deleting_video(self):
        self.assertEqual(self.db.get_video_people(self.video_2), {self.person_1, self.person_2})
        linked_count = self.db.delete_person(self.person_2)
        self.assertEqual(linked_count, 1)
        self.assertIsNotNone(self.db.get_video(self.video_2))
        self.assertEqual(self.db.get_video_people(self.video_2), {self.person_1})

    def test_backup_and_restore(self):
        backup_root = self.root / "База" / "Резервные копии"
        backup_folder = self.db.create_backup(backup_root)
        backup_file = backup_folder / "catalog.db"
        Database.validate_backup(backup_file)
        self.db.delete_video(self.video_1)
        self.assertEqual(self.db.count_videos(), 1)
        safety_folder = self.db.restore_backup(backup_file, backup_root)
        self.assertTrue((safety_folder / "catalog.db").is_file())
        self.assertEqual(self.db.count_videos(), 2)
        self.assertEqual(len(self.db.list_videos({"person": "Анна"})), 1)

    def test_date_and_duration_formatting(self):
        self.assertEqual(display_date("2026-08-12"), "12.08.2026")
        self.assertEqual(display_duration(275), "00:04:35")
        self.assertEqual(parse_date("25.12.2026"), "2026-12-25")
        self.assertEqual(parse_duration("1:02"), 62)
        self.assertEqual(parse_duration("01:02:03"), 3723)
        with self.assertRaises(ValueError):
            parse_date("32.12.2026")
        with self.assertRaises(ValueError):
            parse_duration("01:65")


if __name__ == "__main__":
    unittest.main()
