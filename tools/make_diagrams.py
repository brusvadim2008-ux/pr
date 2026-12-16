"""Генерує діаграми проєкту (PNG) у docs/ за допомогою Graphviz та matplotlib.

Запуск (з кореня проєкту):  python tools/make_diagrams.py
Вихідні .dot-файли зберігаються в docs/diagrams_src/ (їх можна відкрити
або перенести в diagrams.net для редагування).
"""
import os
import subprocess

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(ROOT, "docs")
SRC = os.path.join(DOCS, "diagrams_src")
FONT = "DejaVu Sans"
HEAD = f'''graph [fontname="{FONT}", fontsize=12, dpi=150, pad=0.3];
node  [fontname="{FONT}", fontsize=11];
edge  [fontname="{FONT}", fontsize=10];'''


def render(name: str, dot: str) -> None:
    path = os.path.join(SRC, f"{name}.dot")
    with open(path, "w", encoding="utf-8") as f:
        f.write(dot)
    subprocess.run(["dot", "-Tpng", path, "-o", os.path.join(DOCS, f"{name}.png")],
                   check=True)
    print("OK", name)


# --------------------------------------------------------------- Use Case
USE_CASE = f'''digraph UC {{
  rankdir=LR; splines=true;
  {HEAD}
  keeper  [label="Комірник\\n(адміністратор)", shape=box, style="rounded,filled", fillcolor="#E8F0FE"];
  worker  [label="Працівник\\nмайстерні", shape=box, style="rounded,filled", fillcolor="#E8F0FE"];
  subgraph cluster_sys {{
    label="Система обліку інструментів майстерні"; style=rounded; color="#555555";
    node [shape=ellipse, style=filled, fillcolor="#FFFBE6"];
    uc1 [label="Реєструвати\\nінструменти"];
    uc2 [label="Керувати категоріями"];
    uc3 [label="Реєструвати та\\nредагувати працівників"];
    uc4 [label="Блокувати /\\nрозблоковувати працівника"];
    uc5 [label="Змінювати статус\\n(обслуговування, списання)"];
    uc6 [label="Видати інструмент"];
    uc7 [label="Прийняти інструмент\\n(повернення)"];
    uc8 [label="Перевірити доступність\\nінструмента"];
    uc9 [label="Шукати, фільтрувати,\\nсортувати інструменти"];
    uc10 [label="Переглядати історію\\nта прострочені видачі"];
  }}
  keeper -> uc1; keeper -> uc2; keeper -> uc3; keeper -> uc4; keeper -> uc5;
  keeper -> uc6; keeper -> uc7; keeper -> uc10;
  keeper -> uc8; keeper -> uc9;
  worker -> uc9; worker -> uc8;
  uc6 -> uc8 [style=dashed, label="«include»"];
}}'''

# ------------------------------------------------------------------ Class
CLASS = f'''digraph CD {{
  rankdir=BT; nodesep=0.5; ranksep=0.7;
  {HEAD}
  node [shape=record, style=filled, fillcolor="#FFFFFF"];

  Category [label="{{Category|+ id: int\\l+ name: str\\l|}}"];
  Tool [label="{{Tool|+ id: int\\l+ name: str\\l+ inventory_number: str\\l+ category_id: int\\l+ required_level: int\\l+ status: ToolStatus\\l|+ can_transition_to(s): bool\\l+ change_status(s): None\\l}}"];
  Employee [label="{{Employee|+ id: int\\l+ full_name: str\\l+ personnel_number: str\\l+ position: str\\l+ access_level: int\\l+ is_active: bool\\l|+ can_use(tool): bool\\l}}"];
  ToolIssue [label="{{ToolIssue|+ id: int\\l+ tool_id: int\\l+ employee_id: int\\l+ issued_on: date\\l+ due_on: date\\l+ returned_on: date\\l+ status: IssueStatus\\l|+ is_overdue(today): bool\\l+ days_late(today): int\\l+ close(today): None\\l}}"];
  ToolStatus [label="{{«enumeration»\\nToolStatus|AVAILABLE\\lISSUED\\lMAINTENANCE\\lWRITTEN_OFF\\l}}", fillcolor="#F2F2F2"];
  IssueStatus [label="{{«enumeration»\\nIssueStatus|ACTIVE\\lRETURNED\\l}}", fillcolor="#F2F2F2"];

  WorkshopService [label="{{WorkshopService|- db: Database\\l- rules: List[AccessRule]\\l|+ add_tool(...): Tool\\l+ change_tool_status(id, s): Tool\\l+ delete_tool(id): None\\l+ search_tools(...): List[Tool]\\l+ add_employee(...): Employee\\l+ set_employee_active(id, b): Employee\\l+ check_access(tool_id, emp_id): List[str]\\l+ issue_tool(tool_id, emp_id, days): ToolIssue\\l+ return_tool(issue_id): ToolIssue\\l+ overdue_issues(): List[ToolIssue]\\l}}", fillcolor="#E8F0FE"];
  Database [label="{{Database|- conn: sqlite3.Connection\\l|+ transaction()\\l+ add_tool(t) / get_tool(id)\\l+ list_tools(filters, sort)\\l+ add_issue(i) / close_issue(id, d)\\l+ count_active_issues(emp_id): int\\l}}", fillcolor="#E8F0FE"];

  AccessRule [label="{{«interface»\\nAccessRule|+ check(ctx): Optional[str]\\l}}", fillcolor="#FFFBE6"];
  R1 [label="{{EmployeeActiveRule|}}", fillcolor="#FFFBE6"];
  R2 [label="{{ToolAvailableRule|}}", fillcolor="#FFFBE6"];
  R3 [label="{{AccessLevelRule|}}", fillcolor="#FFFBE6"];
  R4 [label="{{ActiveLimitRule|- max_active: int\\l|}}", fillcolor="#FFFBE6"];

  Tool -> Category [label="  *   1", arrowhead=none, taillabel="", headlabel=""];
  ToolIssue -> Tool [label="  *   1", arrowhead=none];
  ToolIssue -> Employee [label="  *   1", arrowhead=none];
  Tool -> ToolStatus [style=dashed, arrowhead=vee];
  ToolIssue -> IssueStatus [style=dashed, arrowhead=vee];
  WorkshopService -> Database [arrowhead=vee, label="использует"];
  WorkshopService -> AccessRule [arrowhead=odiamond, dir=both, arrowtail=none, label="1..* правил"];
  WorkshopService -> Tool [style=dashed, arrowhead=vee];
  WorkshopService -> Employee [style=dashed, arrowhead=vee];
  WorkshopService -> ToolIssue [style=dashed, arrowhead=vee];
  R1 -> AccessRule [arrowhead=onormal];
  R2 -> AccessRule [arrowhead=onormal];
  R3 -> AccessRule [arrowhead=onormal];
  R4 -> AccessRule [arrowhead=onormal];
}}'''.replace("использует", "використовує")

# ------------------------------------------------------------------ State
STATE = f'''digraph SM {{
  rankdir=LR; nodesep=0.9; ranksep=1.3;
  {HEAD}
  start [shape=circle, style=filled, fillcolor=black, label="", width=0.25];
  end   [shape=doublecircle, style=filled, fillcolor=black, label="", width=0.2];
  node  [shape=box, style="rounded,filled", fillcolor="#E8F0FE", width=1.8, height=0.7];
  AVAILABLE   [label="AVAILABLE\\n(Доступний)"];
  ISSUED      [label="ISSUED\\n(Видано)"];
  MAINTENANCE [label="MAINTENANCE\\n(На обслуговуванні)"];
  WRITTEN_OFF [label="WRITTEN_OFF\\n(Списано)", fillcolor="#F8D7DA"];
  start -> AVAILABLE [label="реєстрація\\nінструмента"];
  AVAILABLE -> ISSUED [label="issue_tool()\\n[усі правила доступу виконано]"];
  ISSUED -> AVAILABLE [label="return_tool()"];
  AVAILABLE -> MAINTENANCE [label="відправити на\\nобслуговування"];
  MAINTENANCE -> AVAILABLE [label="повернути в строй"];
  AVAILABLE -> WRITTEN_OFF [label="списати"];
  MAINTENANCE -> WRITTEN_OFF [label="списати"];
  WRITTEN_OFF -> end;
}}'''

# --------------------------------------------------------------------- ER
ER = f'''digraph ER {{
  rankdir=LR; nodesep=0.8; ranksep=1.4;
  {HEAD}
  node [shape=record, style=filled, fillcolor="#FFFFFF"];
  categories [label="{{categories|PK  id : INTEGER\\l    name : TEXT  UNIQUE NOT NULL\\l}}", fillcolor="#E8F0FE"];
  tools [label="{{tools|PK  id : INTEGER\\l    name : TEXT NOT NULL\\l    inventory_number : TEXT  UNIQUE NOT NULL\\lFK  category_id : INTEGER NOT NULL\\l    required_level : INTEGER  CHECK 1..3\\l    status : TEXT  CHECK (AVAILABLE, ISSUED,\\l              MAINTENANCE, WRITTEN_OFF)\\l}}", fillcolor="#E8F0FE"];
  employees [label="{{employees|PK  id : INTEGER\\l    full_name : TEXT NOT NULL\\l    personnel_number : TEXT  UNIQUE NOT NULL\\l    position : TEXT NOT NULL\\l    access_level : INTEGER  CHECK 1..3\\l    is_active : INTEGER  CHECK 0/1\\l}}", fillcolor="#E8F0FE"];
  issues [label="{{issues|PK  id : INTEGER\\lFK  tool_id : INTEGER NOT NULL\\lFK  employee_id : INTEGER NOT NULL\\l    issued_on : TEXT NOT NULL (ISO дата)\\l    due_on : TEXT NOT NULL\\l    returned_on : TEXT  NULL\\l    status : TEXT  CHECK (ACTIVE, RETURNED)\\l}}", fillcolor="#E8F0FE"];
  categories -> tools [dir=both, arrowtail=tee, arrowhead=crow, label="1 : N"];
  tools -> issues     [dir=both, arrowtail=tee, arrowhead=crow, label="1 : N"];
  employees -> issues [dir=both, arrowtail=tee, arrowhead=crow, label="1 : N"];
}}'''


# --------------------------------------------------------------- Sequence
def sequence_diagram() -> None:
    names = ["Комірник", "ConsoleApp\n(main.py)", "WorkshopService\n(services.py)",
             "AccessRule\n(стратегії)", "Database\n(SQLite)"]
    xs = [1.0, 3.6, 6.6, 9.6, 12.4]
    msgs = [  # (від, до, текст, пунктир)
        (0, 1, "1: Видати інструмент (tool_id, employee_id, днів)", False),
        (1, 2, "2: issue_tool(tool_id, employee_id, days)", False),
        (2, 4, "3: get_tool(), get_employee(), count_active_issues()", False),
        (4, 2, "4: Tool, Employee, кількість активних видач", True),
        (2, 3, "5: check(ctx) — для кожного правила", False),
        (3, 2, "6: None або текст порушення", True),
        ("alt", "[є порушення]  BusinessRuleError → «Помилка: видачу заборонено…»"),
        (2, 4, "7: BEGIN; add_issue(); update_tool_status(ISSUED); COMMIT", False),
        (4, 2, "8: id нової видачі", True),
        (2, 1, "9: ToolIssue (статус «Активна»)", True),
        (1, 0, "10: «Видачу оформлено» + дата повернення", True),
    ]
    fig, ax = plt.subplots(figsize=(15, 8.6))
    ax.set_xlim(0, 13.6)
    ax.set_ylim(0, 11.2)
    ax.axis("off")
    for x, name in zip(xs, names):
        ax.add_patch(FancyBboxPatch((x - 1.0, 10.1), 2.0, 0.85, boxstyle="round,pad=0.05",
                                    fc="#E8F0FE", ec="#333333"))
        ax.text(x, 10.52, name, ha="center", va="center", fontsize=10)
        ax.plot([x, x], [0.4, 10.1], ls="--", color="#888888", lw=1)
    y = 9.5
    for m in msgs:
        if m[0] == "alt":
            ax.add_patch(FancyBboxPatch((4.9, y - 0.35), 8.3, 0.7, boxstyle="square,pad=0",
                                        fc="#FFF4E5", ec="#CC8800", lw=1))
            ax.text(5.05, y, m[1], fontsize=9.5, va="center", color="#7A4B00")
            y -= 0.95
            continue
        a, b, text, dashed = m
        x1, x2 = xs[a], xs[b]
        ax.annotate("", xy=(x2, y), xytext=(x1, y),
                    arrowprops=dict(arrowstyle="->", lw=1.3,
                                    ls="--" if dashed else "-", color="#222222"))
        ax.text((x1 + x2) / 2, y + 0.13, text, ha="center", va="bottom", fontsize=9.3)
        y -= 0.95
    ax.set_title("UML Sequence Diagram: сценарій «Видача інструмента»", fontsize=13)
    fig.savefig(os.path.join(DOCS, "sequence-diagram.png"), dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("OK sequence-diagram")


if __name__ == "__main__":
    os.makedirs(SRC, exist_ok=True)
    render("use-case", USE_CASE)
    render("class-diagram", CLASS)
    render("state-diagram", STATE)
    render("er-diagram", ER)
    sequence_diagram()
