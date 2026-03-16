import os
import psycopg2
from dotenv import load_dotenv

# Load environment variables from the .env file
load_dotenv()

# Get the connection string
DB_URL = os.getenv("NEON_DATABASE_URL")

def setup_database():
    if not DB_URL:
        print("Error: NEON_DATABASE_URL not found. Please check your .env file.")
        return

    print("Connecting to Neon DB...")
    # Connect to Neon DB
    conn = psycopg2.connect(DB_URL)
    c = conn.cursor()

    print("Dropping old tables if they exist...")
    # Drop all old tables so we can recreate them with the new columns
    c.execute('DROP TABLE IF EXISTS users, students, teachers, suggestions, reactions CASCADE')

    print("Creating tables...")
    
    # 1. Create Students Table
    c.execute('''CREATE TABLE students (
        id SERIAL PRIMARY KEY,
        roll_number TEXT UNIQUE,
        password TEXT,
        name TEXT,
        email TEXT,
        phone TEXT
    )''')

    # 2. Create Teachers Table
    c.execute('''CREATE TABLE teachers (
        id SERIAL PRIMARY KEY,
        teacher_id TEXT UNIQUE,
        password TEXT,
        name TEXT,
        email TEXT,
        phone TEXT
    )''')

    # 3. Create Suggestions Table (NOW INCLUDES sender_id and sender_name)
    c.execute('''CREATE TABLE suggestions (
        id SERIAL PRIMARY KEY,
        sender_id TEXT,
        sender_name TEXT,
        text TEXT,
        reply TEXT,
        timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )''')

    # 4. Create Reactions Table
    c.execute('''CREATE TABLE reactions (
        type TEXT PRIMARY KEY,
        count INTEGER
    )''')

    print("Inserting default reactions...")
    reactions = [('interested', 0), ('confused', 0), ('bored', 0), ('fast', 0), ('slow', 0)]
    c.executemany('INSERT INTO reactions (type, count) VALUES (%s, %s)', reactions)

    print("Inserting dummy students...")
    students = [
        ('S01', 'pass123', 'Alice Smith', 'alice@school.edu', '9876543210'),
        ('S02', 'pass123', 'Bob Jones', 'bob@school.edu', '8765432109'),
        ('S03', 'pass123', 'Charlie Brown', 'charlie@school.edu', '7654321098'),
        ('S04', 'pass123', 'Diana Prince', 'diana@school.edu', '6543210987'),
        ('S05', 'pass123', 'Evan Wright', 'evan@school.edu', '5432109876')
    ]
    c.executemany(
        'INSERT INTO students (roll_number, password, name, email, phone) VALUES (%s, %s, %s, %s, %s)', 
        students
    )

    print("Inserting dummy teachers...")
    teachers = [
        ('T01', 'teach123', 'Prof. Alan Turing', 'alan@school.edu', '1112223333'),
        ('T02', 'teach123', 'Prof. Ada Lovelace', 'ada@school.edu', '2223334444'),
        ('T03', 'teach123', 'Prof. Grace Hopper', 'grace@school.edu', '3334445555'),
        ('T04', 'teach123', 'Prof. John von Neumann', 'john@school.edu', '4445556666'),
        ('T05', 'teach123', 'Prof. Margaret Hamilton', 'margaret@school.edu', '5556667777')
    ]
    c.executemany(
        'INSERT INTO teachers (teacher_id, password, name, email, phone) VALUES (%s, %s, %s, %s, %s)', 
        teachers
    )

    # Save changes and close the connection
    conn.commit()
    c.close()
    conn.close()
    print("Success! Neon DB tables created and seeded successfully.")

if __name__ == '__main__':
    setup_database()