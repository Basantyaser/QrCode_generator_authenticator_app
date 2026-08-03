# QR Code Generator

A desktop application for saving learning resources in SQLite and generating a QR code for each resource URL.

Each generated QR code is linked to one database record. The application stores the record data in `qrcode.db` and saves the matching PNG image in `statics_images`.

## Requirements and startup

The app requires Python 3 and these packages:

```powershell
pip install customtkinter qrcode[pil]
python app.py
```

Run the application from any directory. `app.py` uses its own location to find or create the database and the QR-image folder.

> `trial.py` is an old experiment and imports modules that are not part of this project. Run `app.py`.

## Project files

| Path | Purpose |
| --- | --- |
| `app.py` | The complete application: user interface, validation, database access, and QR image creation. |
| `qrcode.db` | Created automatically on first launch. Stores resource records. |
| `statics_images/` | Created automatically if needed. Contains QR PNG images. |
| `README.md` | This guide. |

## What the user enters

| Form field | Stored as | Meaning |
| --- | --- | --- |
| URL | `url` | The HTTP/HTTPS address encoded in the QR image. |
| Type | `type` | The resource category, for example `Video`, `Audio`, or `Reference`. |
| HTML ID | `html_id` | A unique identifier used by the related web content. Duplicate values are not allowed. |
| Lesson Number | `lesson_number` | A positive whole-number lesson identifier. |

## Generation sequence

When **Generate QR Code** is pressed, the information moves through the app in this order:

```text
User fills in form fields
        |
        v
App.generate_qr_code()
  - reads and trims the form values
  - validates required fields, URL, and lesson number
        |
        v
QRCodeManager.generate_qr(...)
  - validates the URL again for direct code callers
        |
        v
DatabaseManager.insert_resource(...)
  - inserts the record into qrcode.db
  - SQLite assigns resource_id
        |
        v
QRCodeManager._reserve_image_file(resource_id)
  - reserves a new filename without overwriting an existing image
        |
        v
qrcode.make(url).save(...)
  - writes the PNG file to statics_images
        |
        v
DatabaseManager.set_image_path(...)
  - stores the exact PNG path on the same database record
        |
        v
App.show_records()
  - refreshes the searchable record list
```

For a normal first record, the generated file is:

```text
statics_images/qr+1.png
```

## Classes and responsibilities

### `App`

`App` is the CustomTkinter window and owns the visible workflow.

| Method | What it does | Checks performed |
| --- | --- | --- |
| `__init__` | Creates the window, `DatabaseManager`, and `QRCodeManager`; builds the controls; displays existing records. | None; setup only. |
| `create_widgets` | Creates the four input fields, generate button, search controls, and read-only record list. | None. |
| `generate_qr_code` | Reads the four fields and starts QR generation. | All fields must be filled; URL must be valid; lesson must be a positive integer; duplicate HTML IDs and busy databases get clear error messages. |
| `show_records` | Reads matching records from the database and prints their details and saved QR path. | None; it safely shows “No matching records found.” |
| `show_all_records` | Clears the search box and lists every record. | None. |
| `on_closing` | Closes the SQLite connection before closing the window. | None. |

### `DatabaseManager`

`DatabaseManager` is the only class that reads or writes `qrcode.db`.

| Method | What it does |
| --- | --- |
| `__init__` | Opens the database, creates the `resources` table when needed, enables safer multi-window SQLite settings, and upgrades old databases. |
| `_add_image_path_column_if_needed` | Adds `image_path` to databases created by older versions, without removing their records. |
| `insert_resource` | Inserts lesson, type, HTML ID, and URL; returns SQLite’s new `resource_id`. |
| `set_image_path` | Saves the exact path of the generated QR image. |
| `delete_resource` | Removes a just-created record when its QR file could not be produced. |
| `search_resources` | Returns all records, or records matching text in ID, lesson, HTML ID, type, or URL. |
| `close_database` | Closes the SQLite connection. |

#### Database-lock protection

The class configures SQLite with:

- `journal_mode=WAL`, which lets readers and writers cooperate better than the default journal mode.
- A 30-second connection timeout and `busy_timeout = 30000`, which makes another app window wait for a currently active write instead of immediately raising `database is locked`.

SQLite still permits only one writer at a time. If another application holds the lock longer than 30 seconds, the UI reports that the database is busy and asks the user to try again.

### `QRCodeManager`

`QRCodeManager` coordinates the database record and its PNG image.

| Method | What it does | Protection provided |
| --- | --- | --- |
| `generate_qr` | Inserts the record, generates the QR image from the URL, and saves the image path back to the record. | Validates the URL again, removes the file and database row if image generation fails. |
| `_reserve_image_file` | Creates a new PNG file using exclusive-create mode before QR data is written. | Prevents one QR image from overwriting another. |

### `is_valid_url(url)`

This helper accepts only URLs with an `http` or `https` scheme and a host name. Examples:

| Value | Result |
| --- | --- |
| `https://example.com/resource` | Accepted |
| `http://example.com` | Accepted |
| `example.com` | Rejected: scheme is missing |
| `ftp://example.com/file` | Rejected: only HTTP/HTTPS is supported |
| `https://example .com` | Rejected: whitespace is not allowed |

## Database structure

The `resources` table contains:

| Column | Type | Rules | Source |
| --- | --- | --- | --- |
| `resource_id` | Integer | Primary key; generated automatically; never reused within the same database. | SQLite |
| `lesson_number` | Integer | Required. | Lesson Number field |
| `html_id` | Text | Required and unique. | HTML ID field |
| `type` | Text | Required. | Type field |
| `url` | Text | Required. | URL field |
| `image_path` | Text | Set after the QR PNG is successfully saved. | `QRCodeManager` |

## Image naming and protection from overwrite

The usual filename format is:

```text
qr+<resource_id>.png
```

For example, database resource ID `12` normally creates:

```text
statics_images/qr+12.png
```

If `qrcode.db` is manually deleted but old images remain, SQLite will create a new record with ID `1`. The application does **not** overwrite an existing `qr+1.png`. It reserves a unique alternative such as:

```text
statics_images/qr+1-a3f91c2e.png
```

That exact alternative filename is written to `image_path`, so the record list continues to show the correct file.

## Search and record confirmation

The lower part of the app is a read-only record list. It displays the database record with:

- Resource ID
- Lesson number
- Type
- HTML ID
- URL encoded in the QR code
- Exact QR image path

Enter text in **Search saved records** and press **Search** or Enter. The search looks through resource ID, lesson number, HTML ID, type, and URL. Use **Show All** to reset the list.

## Error and recovery behavior

| Situation | App behavior |
| --- | --- |
| A field is blank | Shows an error and creates nothing. |
| URL is invalid | Shows an error and creates nothing. |
| Lesson is zero, negative, or not a whole number | Shows an error and creates nothing. |
| `html_id` already exists | SQLite rejects the duplicate and the UI reports it. |
| Existing QR filename is found | Generates a uniquely suffixed filename instead of overwriting the old PNG. |
| QR image cannot be created | Removes the newly inserted database record and the partial image file. |
| Another app is writing to the database | Waits up to 30 seconds, then shows a database-busy message if still locked. |
| Older database lacks `image_path` | Adds the column automatically; existing records are retained. |

## Notes for maintenance

- Do not manually delete `qrcode.db` unless you intentionally want to start a fresh record list. Existing images remain safe, but their old database mappings will no longer be available.
- Back up both `qrcode.db` and the `statics_images` folder together. The database contains the mapping from each resource to its QR image.
- Use the application’s database methods instead of writing SQL directly, so the image-path mapping and rollback behavior remain consistent.
