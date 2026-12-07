"""Hi-TESS 서버 콘솔(계획 81) — 145 에서 WorkBench 와 LogBook 관리 프로그램을 창 하나로 보고 다룬다.

서버를 직접 띄우거나 감시하지 않는다. 각 서버의 관리 프로그램(server_manager.py --hidden)을 띄우고,
logs/control/status.json 을 읽고, 요청 파일을 놓는다(serverguard/control.py). 콘솔을 닫아도 서버는 돈다.
app/ 을 import 하지 않는다(FastAPI 와 DB 초기화가 딸려오지 않게).
"""
