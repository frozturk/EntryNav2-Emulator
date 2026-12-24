@echo off
rem ssh runs this to get the car password from .env.
"%COPY_PYTHON%" -B -c "import sys; sys.path.insert(0, r'%~dp0.'); import copy_from_car as c; print(c.login()[1])"
