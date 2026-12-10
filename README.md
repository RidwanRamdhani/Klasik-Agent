# Version A — Classical Agent: Task Scheduling Assistant

Agent **tanpa LLM** yang menyusun jadwal tugas dengan loop
`Observe → Decide → Act`. Keputusan diambil oleh rule engine Python murni;
LangGraph hanya mengorkestrasi loop.

## Arsitektur

```text
START → observe → decide → act ──(belum finish)──→ observe
                         │
                         └──(finish/abort)──→ END
```

| Komponen | File | Tanggung jawab |
|---|---|---|
| Environment | `environment.py` | state mutable, validasi, snapshot immutable, invariant |
| Domain types | `agent/types.py` | `Task`, `Snapshot`, `Action`, `Decision`, `TraceEntry`, `EnvError` |
| Scoring | `agent/scoring.py` | `score()` dan `rank_key()` murni |
| Rule engine | `agent/rules.py` | `decide(snapshot) -> Decision`, R1/R2/R3 |
| Orkestrasi | `agent/agent.py` | node LangGraph, `SchedulerAgent`, `RunResult`, trace |
| CLI | `cli.py` | input task interaktif atau dari JSON |
| Demo | `main.py` | skenario dasar dan skenario injeksi |
| Test | `tests/` | unit + integration + CLI |

`Environment` di-inject lewat closure, **tidak** disimpan di graph state.
Graph state hanya berisi `snapshot`, `decision`, `step`, `finished`, `history`,
dan `error`.

## Instalasi

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

Python 3.10+; dikembangkan dan diuji dengan Python 3.12 dan `langgraph==1.3.0`.

## Cara menjalankan agent

Ada tiga cara memberi task ke agent.

### 1. Lewat file JSON

Buat file, misalnya `tasks.json`:

```json
{
  "remaining_min": 180,
  "tasks": [
    {
      "id": "A",
      "name": "Laporan mingguan",
      "priority": "High",
      "due_in_days": 1,
      "duration_min": 120
    },
    {
      "id": "B",
      "name": "Review kode",
      "priority": "Medium",
      "due_in_days": 3,
      "duration_min": 60
    }
  ]
}
```

Lalu jalankan:

```powershell
.\.venv\Scripts\python.exe cli.py tasks.json
```

Opsi tambahan:

```powershell
# ubah sisa waktu awal (default 180 menit)
.\.venv\Scripts\python.exe cli.py tasks.json --remaining 240

# paksa batas langkah agent
.\.venv\Scripts\python.exe cli.py tasks.json --max-steps 20
```

File juga boleh hanya berisi list task; `remaining_min` otomatis 180:

```json
[
  {
    "id": "A",
    "priority": "High",
    "due_in_days": 1,
    "duration_min": 120
  }
]
```

Field yang dikenali:

| Field | Wajib | Arti |
|---|---|---|
| `id` | ya | id unik task, dipakai di trace |
| `name` | tidak | nama task; default = `id` |
| `priority` | tidak | `High`, `Medium`, atau `Low`; default `Medium` |
| `due_in_days` | ya | tenggat dalam hari, `>= 0` |
| `duration_min` | ya | durasi dalam menit, `> 0` |

Contoh siap pakai ada di `contoh_tasks.json`:

```powershell
.\.venv\Scripts\python.exe cli.py contoh_tasks.json
```

### 2. Interaktif

```powershell
.\.venv\Scripts\python.exe cli.py
```

Agent akan menanyakan satu task per satu:

```text
Masukkan task satu per satu. ID kosong = selesai.

ID task (kosong=selesai): A
Nama task: Laporan mingguan
Priority [High/Medium/Low] (Medium): High
Due in days (0): 1
Duration (minutes): 120
  + task A ditambahkan

ID task (kosong=selesai):
```

Setelah selesai, agent langsung berjalan dan menampilkan trace keputusan.

### 3. Dari kode Python

```python
from agent.agent import SchedulerAgent
from agent.types import Priority, Task
from environment import Environment

env = Environment(
    [
        Task(
            id="A",
            name="Laporan mingguan",
            priority=Priority.HIGH,
            due_in_days=1,
            duration_min=120,
        ),
        Task(
            id="B",
            name="Review kode",
            priority=Priority.MEDIUM,
            due_in_days=3,
            duration_min=60,
        ),
    ],
    remaining_min=180,
)

result = SchedulerAgent(env).run()
print(result.summary())
for entry in result.history:
    print(entry)
```

Task baru bisa ditambahkan sebelum run atau antar siklus lewat
`env.add_task(Task(...))`. Setelah agent `finish`, task baru diproses dengan run
baru (`SchedulerAgent(env).run()`).

Arti output trace:

| Kolom | Arti |
|---|---|
| `rule` | aturan yang dipilih: R1 postpone, R2 schedule, R3 finish |
| `action` | aksi yang dijalankan |
| `task` | id task yang terkena aksi |
| `before` / `after` | sisa waktu sebelum dan sesudah aksi |
| `score` | skor task saat dijadwalkan |
| `status` | `ok`, `rejected`, atau `abort` |

Setelah trace, CLI menampilkan **Jadwal akhir** dalam urutan eksekusi, lengkap
dengan nama, priority, durasi, dan waktu mulai/selesai kumulatif (menit ke-berapa
dari awal jadwal). Task yang tidak muat ditampilkan terpisah sebagai
`Ditunda (tidak masuk jadwal)`, diikuti sisa waktu.

## Demo skenario

```powershell
.\.venv\Scripts\python.exe main.py
```

Output skenario dasar:

```text
=== Skenario dasar (180 menit) ===
step  rule  action    task  before  after  score  status
   1  R2    schedule  A        180     60      6  ok
   2  R2    schedule  B         60      0      4  ok
   3  R1    postpone  C          0      0      2  ok
   4  R3    finish    -          0      0      -  ok

=== Jadwal akhir ===
 #  id        nama                      priority  durasi   mulai  selesai
-------------------------------------------------------------------------
 1  A         Task A                    High         120       0      120
 2  B         Task B                    Medium        60     120      180
(mulai/selesai dalam menit, dihitung dari awal jadwal)

Ditunda (tidak masuk jadwal):
  - C (Task C) - 30 menit, due 7 hari

Sisa waktu: 0 menit
```

Output skenario injeksi (D masuk setelah `act` siklus 1):

```text
step  rule  action    task  before  after  score  status
   1  R2    schedule  A        180     60      6  ok
   2  R2    schedule  D         60      0      6  ok
   3  R1    postpone  B          0      0      4  ok
   4  R1    postpone  C          0      0      2  ok
   5  R3    finish    -          0      0      -  ok

=== Jadwal akhir ===
 #  id        nama                      priority  durasi   mulai  selesai
-------------------------------------------------------------------------
 1  A         Task A                    High         120       0      120
 2  D         Task D                    High          60     120      180
(mulai/selesai dalam menit, dihitung dari awal jadwal)

Ditunda (tidak masuk jadwal):
  - B (Task B) - 60 menit, due 3 hari
  - C (Task C) - 30 menit, due 7 hari

Sisa waktu: 0 menit
```

## Menjalankan test

```powershell
.\.venv\Scripts\python.exe -m pytest
```

Cakupan test:

- skor semua kombinasi priority × deadline dan seluruh tie-break,
- `decide()` murni untuk R1/R2/R3,
- validasi environment dan penolakan aksi tanpa mutasi state,
- trace persis skenario dasar dan skenario injeksi (termasuk injeksi lewat `graph.stream()`),
- 10 task selesai tanpa abort,
- `MAX_STEPS` rendah → abort eksplisit + daftar Pending,
- environment kosong, task pas, task kelebihan 1 menit, semua task terlalu besar,
- `act` fail-fast saat environment menolak aksi,
- lifecycle `add_task` setelah finish (run baru),
- snapshot immutable dan tidak memutasi environment,
- CLI: input JSON valid, field wajib hilang, dan JSON rusak.

## Aturan dan skor

Skor = poin priority + poin deadline:

| Priority | Poin | Deadline | Poin |
|---|---|---|---|
| High | 3 | ≤ 1 hari | 3 |
| Medium | 2 | ≤ 3 hari | 2 |
| Low | 1 | lainnya | 1 |

Skor bersifat aditif: `Medium` due besok (5) mengalahkan `High` due 7 hari (4).
Tie-break: skor tertinggi → deadline terdekat → durasi terpendek → `id`
ascending.

Rules diperiksa berurutan, satu aksi per siklus:

- **R1** — ada task Pending yang durasinya > sisa waktu → `postpone_task` untuk
  `id` terkecil (deterministik).
- **R2** — ada task Pending → `schedule_task` untuk skor tertinggi di antara
  task yang feasible.
- **R3** — tidak ada task Pending → `finish`.

## Keputusan yang dikunci

| Topik | Keputusan |
|---|---|
| R1 | `postpone_key = (task.id,)`, deterministic fallback |
| Batas langkah | `max_steps = jumlah_task + 5` (default), abort eksplisit `MAX_STEPS_REACHED` |
| `recursion_limit` | `3 * max_steps + 20` |
| Injeksi task | `graph.stream()` + `env.add_task(D)` setelah chunk `act` pertama |
| Aksi | `Action`/`Decision` terstruktur; `EnvError.code` stabil |
| `act` | fail-fast, tanpa retry, satu penolakan → abort |
| `finish` | sinyal kontrol agent, bukan method environment |
| Env/state | env via closure; `Snapshot` immutable; graph state bebas env |
| Lifecycle | `add_task` sebelum run atau antar siklus; setelah finish perlu run baru |

Kode error environment: `TASK_NOT_FOUND`, `TASK_NOT_PENDING`,
`INSUFFICIENT_TIME`, `DUPLICATE_ID`, `INVALID_TASK`, `MAX_TASKS_REACHED`,
`STALE_STATE` (disiapkan), `INVARIANT_VIOLATED`.

## Batasan

- Hanya memahami input terstruktur; tidak ada LLM, prompt, atau API key.
- Bobot skor ditentukan manual.
- Greedy: tidak mencari kombinasi task yang optimal (bukan knapsack).
- Task Scheduled tidak bisa dibatalkan (tidak ada preemption).
- Postponed bersifat terminal; tidak ada retry.
- Tidak ada multi-resource dan tidak bergantung pada waktu dinding.
- `add_task` tidak boleh dipanggil di tengah siklus kecuali lewat test harness
  `graph.stream()` yang sudah disepakati.

## Struktur proyek

```text
environment.py
cli.py           # input task interaktif atau dari JSON
contoh_tasks.json
agent/
  __init__.py
  agent.py       # graph, node, runner, trace
  rules.py       # R1/R2/R3 dan decide
  scoring.py     # score, rank_key, config
  types.py       # Action, Decision, TraceEntry, Snapshot, Task
tests/
  test_environment.py
  test_scoring.py
  test_rules.py
  test_agent.py
  test_cli.py
main.py
pyproject.toml
README.md
```
