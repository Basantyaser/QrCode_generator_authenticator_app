import sqlite3
from pathlib import Path
from tkinter import messagebox
from urllib.parse import urlparse
from uuid import uuid4

import customtkinter as ctk
import qrcode as qr


def is_valid_url(url):
    """Accept only complete web URLs that a user can open in a browser."""
    if not url or any(character.isspace() for character in url):
        return False

    parsed_url = urlparse(url)
    return parsed_url.scheme in {"http", "https"} and bool(parsed_url.netloc)


class App(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("QR Code Generator")
        self.geometry("760x600")
        self.minsize(650, 500)

        self.database = DatabaseManager()
        self.qr_manager = QRCodeManager(self.database)
        self.create_widgets()
        self.show_records()
        self.protocol("WM_DELETE_WINDOW", self.on_closing)

    def create_widgets(self):
        ctk.CTkLabel(self, text="Enter URL:").grid(row=0, column=0, padx=10, pady=10, sticky="w")
        ctk.CTkLabel(self, text="Enter Type:").grid(row=1, column=0, padx=10, pady=10, sticky="w")
        ctk.CTkLabel(self, text="Enter HTML ID:").grid(row=2, column=0, padx=10, pady=10, sticky="w")
        ctk.CTkLabel(self, text="Enter Lesson Number:").grid(row=3, column=0, padx=10, pady=10, sticky="w")

        self.url_entry = ctk.CTkEntry(self, width=520)
        self.type_entry = ctk.CTkEntry(self, width=520)
        self.html_id_entry = ctk.CTkEntry(self, width=520)
        self.lesson_number_entry = ctk.CTkEntry(self, width=520)
        self.url_entry.grid(row=0, column=1, padx=10, pady=10, sticky="ew")
        self.type_entry.grid(row=1, column=1, padx=10, pady=10, sticky="ew")
        self.html_id_entry.grid(row=2, column=1, padx=10, pady=10, sticky="ew")
        self.lesson_number_entry.grid(row=3, column=1, padx=10, pady=10, sticky="ew")

        ctk.CTkButton(self, text="Generate QR Code", command=self.generate_qr_code).grid(
            row=4, column=0, columnspan=2, padx=10, pady=10
        )

        ctk.CTkLabel(self, text="Search saved records:").grid(
            row=5, column=0, padx=10, pady=10, sticky="w"
        )
        self.search_entry = ctk.CTkEntry(
            self, width=520, placeholder_text="Search by ID, lesson, HTML ID, type, or URL"
        )
        self.search_entry.grid(row=5, column=1, padx=10, pady=10, sticky="ew")
        self.search_entry.bind("<Return>", lambda _event: self.show_records())

        button_frame = ctk.CTkFrame(self, fg_color="transparent")
        button_frame.grid(row=6, column=0, columnspan=2, padx=10, pady=(0, 10))
        ctk.CTkButton(button_frame, text="Search", command=self.show_records).grid(row=0, column=0, padx=5)
        ctk.CTkButton(button_frame, text="Show All", command=self.show_all_records).grid(row=0, column=1, padx=5)

        # This read-only area shows the database record next to the exact QR image path.
        self.records_textbox = ctk.CTkTextbox(self, width=700, height=260)
        self.records_textbox.grid(row=7, column=0, columnspan=2, padx=10, pady=10, sticky="nsew")
        self.records_textbox.configure(state="disabled")

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(7, weight=1)

    def generate_qr_code(self):
        lesson = self.lesson_number_entry.get().strip()
        media_type = self.type_entry.get().strip()
        html_id = self.html_id_entry.get().strip()
        url = self.url_entry.get().strip()

        if not lesson or not media_type or not html_id or not url:
            messagebox.showerror("Error", "All fields are required.")
            return

        if not is_valid_url(url):
            messagebox.showerror("Error", "Enter a valid HTTP or HTTPS URL, for example https://example.com.")
            return

        try:
            lesson_number = int(lesson)
            if lesson_number < 1:
                raise ValueError
            record_id, image_path = self.qr_manager.generate_qr(
                lesson_number=lesson_number,
                media_type=media_type,
                html_id=html_id,
                url=url,
            )
        except ValueError:
            messagebox.showerror("Error", "Lesson number must be a positive whole number.")
        except sqlite3.IntegrityError:
            messagebox.showerror("Error", "HTML ID must be unique.")
        except sqlite3.OperationalError as error:
            # SQLite waits up to 30 seconds, then gives a useful error if another app still holds the lock.
            messagebox.showerror("Database Error", f"The database is busy. Please try again.\n\n{error}")
        except Exception as error:
            messagebox.showerror("Error", f"Could not generate QR code: {error}")
        else:
            messagebox.showinfo(
                "Success", f"QR code created for record {record_id}.\nSaved to: {image_path}"
            )
            self.show_records()

    def show_records(self):
        """Display records matching the optional search text."""
        search_term = self.search_entry.get().strip()
        records = self.database.search_resources(search_term)

        self.records_textbox.configure(state="normal")
        self.records_textbox.delete("1.0", "end")
        if not records:
            self.records_textbox.insert("end", "No matching records found.")
        else:
            for record in records:
                self.records_textbox.insert(
                    "end",
                    f"ID: {record['resource_id']} | Lesson: {record['lesson_number']} | "
                    f"Type: {record['type']}\nHTML ID: {record['html_id']}\n"
                    f"URL: {record['url']}\nQR image: {record['image_path'] or 'Not recorded'}\n\n",
                )
        self.records_textbox.configure(state="disabled")

    def show_all_records(self):
        self.search_entry.delete(0, "end")
        self.show_records()

    def on_closing(self):
        self.database.close_database()
        self.destroy()


class DatabaseManager:
    def __init__(self, database_path=None):
        database_path = database_path or Path(__file__).resolve().parent / "qrcode.db"

        # WAL and busy_timeout let separate app windows wait for each other instead of failing immediately.
        self.db = sqlite3.connect(database_path, timeout=30)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA busy_timeout = 30000")

        self.db.execute(
            """
            CREATE TABLE IF NOT EXISTS resources (
                resource_id INTEGER PRIMARY KEY AUTOINCREMENT,
                lesson_number INTEGER NOT NULL,
                html_id TEXT NOT NULL UNIQUE,
                type TEXT NOT NULL,
                url TEXT NOT NULL,
                image_path TEXT
            )
            """
        )
        self._add_image_path_column_if_needed()
        self.db.commit()

    def _add_image_path_column_if_needed(self):
        """Upgrade databases created by older versions without deleting their records."""
        columns = {row["name"] for row in self.db.execute("PRAGMA table_info(resources)")}
        if "image_path" not in columns:
            self.db.execute("ALTER TABLE resources ADD COLUMN image_path TEXT")

    def insert_resource(self, lesson_number, media_type, html_id, url):
        cursor = self.db.execute(
            """
            INSERT INTO resources (lesson_number, html_id, type, url)
            VALUES (?, ?, ?, ?)
            """,
            (lesson_number, html_id, media_type, url),
        )
        self.db.commit()
        return cursor.lastrowid

    def set_image_path(self, record_id, image_path):
        self.db.execute("UPDATE resources SET image_path = ? WHERE resource_id = ?", (str(image_path), record_id))
        self.db.commit()

    def delete_resource(self, record_id):
        """Remove the new database row if its matching QR image could not be produced."""
        self.db.execute("DELETE FROM resources WHERE resource_id = ?", (record_id,))
        self.db.commit()

    def search_resources(self, search_term=""):
        if not search_term:
            return self.db.execute("SELECT * FROM resources ORDER BY resource_id DESC").fetchall()

        pattern = f"%{search_term}%"
        return self.db.execute(
            """
            SELECT * FROM resources
            WHERE CAST(resource_id AS TEXT) LIKE ?
               OR CAST(lesson_number AS TEXT) LIKE ?
               OR html_id LIKE ?
               OR type LIKE ?
               OR url LIKE ?
            ORDER BY resource_id DESC
            """,
            (pattern, pattern, pattern, pattern, pattern),
        ).fetchall()

    def close_database(self):
        self.db.close()


class QRCodeManager:
    def __init__(self, database, output_directory=None):
        self.database = database
        self.output_directory = output_directory or Path(__file__).resolve().parent / "statics_images"

    def _reserve_image_file(self, record_id):
        """Open an unused file exclusively, so an existing QR image can never be overwritten."""
        self.output_directory.mkdir(parents=True, exist_ok=True)
        filename = f"qr+{record_id}.png"

        while True:
            image_path = self.output_directory / filename
            try:
                return image_path, image_path.open("xb")
            except FileExistsError:
                # This happens after a database reset. Keep the record ID in the name and add a unique suffix.
                filename = f"qr+{record_id}-{uuid4().hex[:8]}.png"

    def generate_qr(self, lesson_number, media_type, html_id, url):
        """Store data, generate a collision-safe QR image, and save its exact path with the record."""
        # Keep URL validation here too, so direct calls cannot bypass the form validation.
        if not is_valid_url(url):
            raise ValueError("A valid HTTP or HTTPS URL is required.")

        record_id = self.database.insert_resource(lesson_number, media_type, html_id, url)
        image_path = None

        try:
            image_path, image_file = self._reserve_image_file(record_id)
            with image_file:
                qr.make(url).save(image_file, format="PNG")
            self.database.set_image_path(record_id, image_path)
        except Exception:
            if image_path and image_path.exists():
                image_path.unlink()
            self.database.delete_resource(record_id)
            raise

        return record_id, image_path


if __name__ == "__main__":
    app = App()
    app.mainloop()
