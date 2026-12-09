# Version A — Classical Agent: Task Scheduling Assistant

Agent **tanpa LLM** yang menyusun jadwal tugas dengan loop
`Observe → Decide → Act`. Keputusan diambil oleh rule engine Python murni;
LangGraph hanya mengorkestrasi loop. Semua keputusan desain mengikuti
[`desain_A_classical_agent.txt`](desain_A_classical_agent.txt),
[`solusi.md`](solusi.md), dan [`hardening.md`](hardening.md).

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
| Demo | `main.py` | skenario 9.1 dan 9.2 |
| Test | `tests/` | unit + integration |

`Environment` di-inject lewat closure, **tidak** disimpan di graph state.
Graph state hanya berisi `snapshot`, `decision`, `step`, `finished`, `history`,
dan `error`.

## Instalasi

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

Python 3.10+; dikembangkan dan diuji dengan Python 3.12 dan `langgraph==1.3.0`.

## Menjalankan demo

```powershell
.\.venv\Scripts\python.exe main.py
```

Output skenario 9.1:

```text
=== 9.1 Dasar (180 menit) ===
step  rule  action    task  before  after  score  status
   1  R2    schedule  A        180     60      6  ok
   2  R2    schedule  B         60      0      4  ok
   3  R1    postpone  C          0      0      2  ok
   4  R3    finish    -          0      0      -  ok
```

Output skenario 9.2 (D masuk setelah `act` siklus 1):

```text
step  rule  action    task  before  after  score  status
   1  R2    schedule  A        180     60      6  ok
   2  R2    schedule  D         60      0      6  ok
   3  R1    postpone  B          0      0      4  ok
   4  R1    postpone  C          0      0      2  ok
   5  R3    finish    -          0      0      -  ok
```

## Menjalankan test

```powershell
.\.venv\Scripts\python.exe -m pytest
```

Cakupan test:

- skor semua kombinasi priority × deadline dan seluruh tie-break,
- `decide()` murni untuk R1/R2/R3,
- validasi environment dan penolakan aksi tanpa mutasi state,
- trace persis 9.1 dan 9.2 (termasuk injeksi lewat `graph.stream()`),
- 10 task selesai tanpa abort,
- `MAX_STEPS` rendah → abort eksplisit + daftar Pending,
- environment kosong, task pas, task kelebihan 1 menit, semua task terlalu besar,
- `act` fail-fast saat environment menolak aksi,
- lifecycle `add_task` setelah finish (run baru),
- snapshot immutable dan tidak memutasi environment.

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
| Injeksi 9.2 | `graph.stream()` + `env.add_task(D)` setelah chunk `act` pertama |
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
main.py
pyproject.toml
README.md
```
