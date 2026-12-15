import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
EMPLOYEE_FILE = PROJECT_ROOT / "data" / "employees.json"


def get_employee(employee_id: str):
    if not employee_id:
        return None

    try:
        with open(EMPLOYEE_FILE, "r", encoding="utf-8") as file:
            employees = json.load(file)

        for employee in employees:
            if employee["employee_id"].upper() == employee_id.strip().upper():
                return employee

        return None

    except FileNotFoundError:
        raise RuntimeError("Employee data file was not found.")

    except json.JSONDecodeError as exc:
        raise RuntimeError("Employee data contains invalid JSON.") from exc