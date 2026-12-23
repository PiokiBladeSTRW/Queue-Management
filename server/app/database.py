
import sqlite3
import time
from datetime import datetime
from pathlib import Path


BASE_DIR = Path(__file__).parent.parent
DB_DIR = BASE_DIR / "database"
DB_NAME = DB_DIR / "tokens.db"

# setting up  database
def setup_database(db_name = None):
    global DB_NAME
    if(db_name):
        DB_NAME = DB_DIR / db_name

    DB_DIR.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS tokens (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            display_id INTEGER NOT NULL,
            user_name TEXT NOT NULL,
            tier INTEGER NOT NULL,
            queue_order INTEGER NOT NULL,
            service_pos INTEGER,
            status TEXT NOT NULL,
            issued_at INT NOT NULL,
            called_at INT,
            served_at INT,
            cancelled_at INT
        )
    """)

    # # Update DB to newer version code
    # cursor.execute("PRAGMA table_info(tokens)")
    # columns = [column[1] for column in cursor.fetchall()]

    # if "serving_started_at" not in columns:
    #     cursor.execute("""
    #         ALTER TABLE tokens
    #         ADD COLUMN serving_started_at TEXT
    #     """)

    conn.commit()
    conn.close()

    print("Database setup successful!")


# adding a new token
def add_token(user_name: str, queue_tier:int, status="Waiting"):
    conn = sqlite3.connect(DB_NAME, timeout = 10.0, isolation_level=None)
    cursor = conn.cursor()

    issued_at = int(time.time())

    today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    midnight_epoch = int(today.timestamp())

    # Lock method to avoid Token ID duplication
    cursor.execute("BEGIN EXCLUSIVE")

    cursor.execute("""
        SELECT MAX(display_id)
        FROM tokens
        WHERE issued_at >= ?
    """, (midnight_epoch,))

    result = cursor.fetchone()[0]

    display_id: int = 1
    if(result):
        display_id = result + 1

    cursor.execute("""
        SELECT MAX(queue_order)
        FROM tokens
        WHERE tier = ?
    """, (queue_tier,))

    result = cursor.fetchone()[0]
    queue_order :int = 0  
    if(result):
        queue_order = result+1
    

    cursor.execute("""
        INSERT INTO tokens (
            display_id,
            user_name,
            tier,
            queue_order,
            status,
            issued_at
        )
        VALUES (?, ?, ?, ?, ?, ?)
    """, (display_id, user_name, queue_tier, queue_order, status, issued_at))

    token_id = cursor.lastrowid
    cursor.execute("COMMIT")

    conn.commit()
    conn.close()

    return (token_id, display_id, issued_at)


# change token status and record timestamps
def change_status(token_id, new_status):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    current_time = int(time.time())

    if new_status == "Served":
        cursor.execute("""
            UPDATE tokens
            SET status = ?, served_at = ?
            WHERE id = ?
        """, (new_status, current_time, token_id))

    elif new_status == "In Service":
        cursor.execute("""
            UPDATE tokens
            SET status = ?
            WHERE id = ?
        """, (new_status, token_id))

    elif new_status == "Cancelled":
        cursor.execute("""
            UPDATE tokens
            SET status = ?, cancelled_at = ?
            WHERE id = ?
        """, (new_status, current_time, token_id))

    else:
        cursor.execute("""
            UPDATE tokens
            SET status = ?
            WHERE id = ?
        """, (new_status, token_id))    
        
    conn.commit()
    conn.close()

# Change Token Service Pos
def change_service_pos(token_id, service_pos):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    current_time = int(time.time())

    cursor.execute("""
        UPDATE tokens
        SET service_pos = ?
        WHERE id = ?
    """, (service_pos, token_id))

    if(service_pos == 0):
        cursor.execute("""
            UPDATE tokens
            SET called_at = ?
            WHERE id = ?
        """, (current_time, token_id))

    conn.commit()
    conn.close()

# Clean Database
def wipe_database():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("DELETE FROM tokens")
    cursor.execute("DELETE FROM sqlite_sequence WHERE name='tokens'")
    conn.commit()
    conn.close()

# Getting all tokens
def get_all_tokens():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    cursor.execute("""
        SELECT
            id,
            display_id,
            user_name,
            tier,
            queue_order,
            status,
            issued_at,
            called_at,
            served_at,
            cancelled_at
        FROM tokens
        ORDER BY queue_order ASC
    """)

    rows = cursor.fetchall()

    conn.close()

    return rows


#  getting waiting tokens
def get_waiting_tokens():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    cursor.execute("""
        SELECT id, display_id, user_name, tier, issued_at
        FROM tokens
        WHERE status = 'Waiting'
        ORDER BY queue_order ASC
    """)

    rows = cursor.fetchall()

    conn.close()

    return rows

# Get Last Serving Token
def get_receiving_token():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    cursor.execute("""
        SELECT id, display_id, user_name, tier, issued_at
        FROM tokens
        WHERE status = 'In Service'
        ORDER BY service_pos ASC
    """)

    rows = cursor.fetchall()

    conn.close()

    return rows

#  displaying all tokens in table format
def display_tokens():
    tokens = get_all_tokens()

    headers = [
        "ID",
        "Token",
        "User Name",
        "Queue Tier",
        "Status",
        "Issued At",
        "Called At",
        "Served At",
        "Cancelled At"
    ]

    widths = [5, 10, 10, 10, 13, 21, 22, 21, 22]

    total_width = sum(widths) + 3 * (len(widths) - 1)

    print("\n" + "=" * total_width)
    print("DIGITAL QUEUE MANAGEMENT SYSTEM".center(total_width))
    print("=" * total_width)

    # printing table headings
    print(" | ".join(
        headers[i].ljust(widths[i])
        for i in range(len(headers))
    ))

    print("-" * total_width)

    # Print records
    if not tokens:
        print("No tokens found.".center(total_width))
    else:
        for token in tokens:
            row = [
                str(token[0]),
                str(token[1]),
                str(token[2]),
                str(token[3]),
                str(token[4]),
                str(token[5] or "N/A"),
                str(token[6] or "N/A"),
                str(token[7] or "N/A"),
                str(token[8] or "N/A")
            ]

            print(" | ".join(
                row[i].ljust(widths[i])
                for i in range(len(row))
            ))

    print("=" * total_width)


#  main program
if __name__ == "__main__":\

    setup_database()

    display_tokens()

    # # generating sample tokens
    # token1 = add_token("A001")
    # token2 = add_token("A002")
    # token3 = add_token("A003")
    # token4 = add_token("A004")
    

    # print("\nTokens generated successfully!")

    # # updating token statuses
    # change_status(token1, "In Service")
    # change_status(token1, "Served")
    # change_status(token2, "In Service")
    # change_status(token2, "Served")
    # change_status(token3, "In Service")
   

    # # displaying all tokens
    # display_tokens()
