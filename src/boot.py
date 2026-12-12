# boot.py — runs once on every power-up/reset, before main.py.
# Keep this minimal: a crash here can make the board hard to recover.
import gc

gc.collect()
