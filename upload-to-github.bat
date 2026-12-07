@echo off
setlocal EnableExtensions DisableDelayedExpansion

rem upload-to-github.bat
rem Double-click this file after filling in the CONFIGURATION block below.
rem The GUI is embedded; this BAT can be compiled as a single file.
rem It creates one ZIP with the source folder structure preserved and uploads
rem that archive to the configured server over legacy SCP/SSH.

rem ===================== CONFIGURATION =====================
rem Folder whose contents will be archived.
set "SOURCE_DIR=C:\PUT\SOURCE\FOLDER\HERE"

rem Optional folders below SOURCE_DIR that must not be archived.
rem Use a relative path from SOURCE_DIR; leave unused entries empty.
set "EXCLUDE_DIR_1="
set "EXCLUDE_DIR_2="
set "EXCLUDE_DIR_3="
set "EXCLUDE_DIR_4="

rem SCP/SSH server settings. Run setup-sftp-server.sh on the server first.
set "SERVER_HOST=195.170.163.58"
set "SERVER_PORT=22"
set "SERVER_USER=root"
set "SERVER_REMOTE_DIR=/root"
set "SERVER_ARCHIVE_NAME=source-upload.zip"

rem The native scp.exe program will ask for the password at upload time.
rem Do not put the password in this BAT file.
set "SERVER_PASSWORD="

rem The server host key was not provided. Set 1 for first-run convenience.
rem For stricter verification, set 0 after configuring the OpenSSH known-hosts file.
set "SERVER_INSECURE=1"
rem =========================================================

set "POWERSHELL_EXE=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"
set "OLLIE_GUI_FILE=%TEMP%\ollie-gui-%RANDOM%-%RANDOM%.ps1"
set "OLLIE_GUI_GZ=%TEMP%\ollie-gui-%RANDOM%-%RANDOM%.gz"
set "ARCHIVE_FILE=%TEMP%\server-upload-%RANDOM%-%RANDOM%.zip"
set "OLLIE_GUI_STARTED=0"
set "RESULT=1"
set "SERVER_REMOTE_PATH=%SERVER_REMOTE_DIR%/%SERVER_ARCHIVE_NAME%"

rem Embedded GUI/archive helper, split into short lines for Quick Batch Compiler.
set "OLLIE_GUI_B64_01=H4sIAAAAAAACA808/XMbx3W/46/YKpwCVwFnACREiionokhKYk1ZHIKy5Mga+QgsyYsOd8jdgZQic0ZxrNjyh6zGrT3+ytRp0rhuLTvpjC3bsj3TP6UlKOmn/gt9bz/udu8WEEg7aTU2eNh7+/Z973v7gR+RU+cWL584t7g0PzNZ6Dqh0ykVCPy7GG27cWvz0ticF0R0lXp0A96VM+9C6sR0NmxtultUvotD19+4NCZaV4IgNr9ZduLNDL5zXS9w2s1WN9MDWk4HkcTj+jFrWg7COA94LqJhvnWFdoLYNCS8W/Qj2uqFtGAVCk0aV5rQrRWfCdqUVJ6mYeQGPlkCPqO4MLYQhkE424qhbTmk6zSkfouSGVJsxkG3WCjMttuV1Wtd6DkbRbSz5l17yulQ0rwWxbRjn3f9drAd2SeDsBM9BnY+dLaB+kIhDp0uuc6oHuvQKHI2cMCxy/bC1RbtIiX2atBkrJYsBhaH10QHxupW4LYvXTSRYJ/h+E4EVy9NTzc3g+1S0k0dr6y1FsFkSBQ7YdzrEooCKeoAjxvrRC+OAz+CIc8+ub+ei63Ah25MC0lHzvQO+2w5oFWF+fOhG9MKg0+4UcDpVTcmtcJOoWAeebbb9VzA6fJhfWfNo0+7Uc/xmvE1j0Yg8FE6glXNBZ0ufIX+q/RqvEL9NkWNzdN1p+fFpbF1x4soGOBY"
set "OLLIE_GUI_B64_02=K9p0wm4z6IXMsI4XC70IAIVZHNO+SSMxt8q/9fnMe43UY4VCt7cGxJKIOh5tk5bnRBE563kuOG/Pb3NtkWnCHwpcuN3Q3QKfIGtB4JHNYIuGgIi94Miy/YVpppoBmTAZluYCPw4DIVAb3XfZARcnz2uWwf7poLOexyCBs0X/fGfEXmfBZTruz2l7PgBK6YneOnhxGXymR61jSeeTnsPJAxUkzzY+6TCgZwpBE4KAfSIIQadNQA19qinYqrOGwQEacYy0fa4XRmCVM+Ihsk87fjt9vUIjRHV4hrQx+KKsr5Nz3TY8MLGu0A0XxXqM7KSdzgS9iC74MQ0zHZmGJAlk0d9yPBdRmfovUWeLDujPzHQAgp2CZhkYdkwEZ+zAXSel82473iR/S+rk+efJaepubMb4zUqArmtaDWncC/2UajEwlxoOAjTQLRd4AYp5SwrMPaF0CqLqptuKcEogXfyYIT7dJmp7yRpEAXawIX4vgJV3I1qqlgn8x9mokFpZMgHPilEpBPLBhEgQm2VkB4WT8PJX0KnneQNpEnD2vBt1Yc4uaSg1BcFU2IrB1VGpodsWujrrMxcqsc+FLerHs+FGRGhWY9SWQrKbHZjeN0GgbLacIdp3exZ8c9ZzneiYqe+cB54Dg8EUGpMZzhv5MTnhtK7MBR54xjThL+2kyTpW+L56FN2aAZjvibAXbZJ1"
set "OLLIE_GUI_B64_03=F8blndLWEjN4Tb4/JowG+2QYdEAwa6V6o1Em9fHJMqlNNSwNdjoHOwGwtaNgJJN1K0/OMvVJ0Is916eCFGgpGcebOAoftQmrTMbt6vrIFjoO8KmFTioWOpmxUEVFJ10MsSBAlFGZZOw0A4yzDQMWjOTgd3LK41kLTkNOTNb5H6EJ5c1w9cUwnfKnnA6z8quD5IDziYY1UGycCJha3A2/wwxTkJK02HMU4+sxU7clYHu/XVfAFR1/w6MnYS6FMBklsUG2l2pAOP4vtVefUNRXnxiuEpEZYtZRJidhKiynIiuLIcuCAUPE2CkUj6tpLX5C0uL6LuY2RE9XKisyJW6LlNalETleKhpzpLbnFcukmElasBXyoPWez7Jscgoycll+LIdBC3I4obPjabKKQPJlRcnRSdP1QObeNcwBXL9HM/nB+U0gt3J27acgbJjlIKkWWFgmXnF9JF6OjsTK53kaXcGM3xKCsjCHTGjG+T4hGjM/j8bUk0k5yJqUxpwYuO7GLFcgybeKF5Px9Pvhw5ZioGNdThxFGzleMkjG0maOFN6eAz0DdvozUrUyJs8gk/FNEGkijVVYKgTiRsQPYhL2fB9VV9R67RjmbFMsAHFQB5L2hFwCYk9JzxKjFzdJNokSTyxgsZ0gsOG5AvaG1qkZBnQYQm62jpD/fkRWNymRhHaca2QTkyWsI2A+XaPx"
set "OLLIE_GUI_B64_04=NoVQTv1eh4Ys+yeQ1GnU2QNwgks5Hmlt0tYVwOMF25B+tWBujsj2Jo3BTgmUKiApD+wopB2Yo2FASMK2qD2Aj/SpicVapelR2iWVMxDLXah4A4w1E9WqmhqMccwYY4daGLOZBFZa10as286Yy6KZAkmehxAULoC6NacDHe1YpPLTADSPXpZgiDdDEMShxOBaQc9rM5tbo1CoQJYD9UriXzYETTnQ8uJ8NM0oOKQyaDTjbScyICtqLo2igILb67VpG9c0ZBBSlkxYAbuM3wFBWDoDmnfiAMwVqnVWXlxKweTSBKISAYQrIJKF38XFszZOp1A+wtgne2ImZj0UJXB4e4n6Gzg3gArGNRUk+CTkauh2Fvx2qfhs0VIlo0TT46Ux6m9NL1yYWzo3v3B5fnHlMqS0uba6oW3c0DZhDY+6FdSnlMj09GL0FDB7Njy/Capqdp0WLY1dhjibQZK1o5xbja33WGI3QJClvwNrq7C0UQoJhrFyaJiUEdVAGZsG5T1ysh4ccNIYyfsafFqfY1ZpFFcWI2mTjJEfxCTTRTLWHDD5Xrx0aUwzf9Vo0whOFRAWxrU+VqbsY0PZCz/rQVGp9y2TizxvYcsmoRuxZZSzYRuD5OKGDwPOORGFmBHoSTpHyeJddN5Ff9FIOkxAFaMit4xlJxdcLk/S9IdFsqasp+h2hedIYvHzh4se5QP3"
set "OLLIE_GUI_B64_05=hhwGciI2S6naRM0wlywxE2OGVVkCXwwdj7sLEyV7wXJCzK1wOgo1iYnQLTLDthuCFSFB7YDyrAHmzCie5ti0GP1/EgMZINUCvJwB9bBfYdwLTCkRg2SlCFmlCdejt2hlEbKuwR2GJy5CWsNXkUGAaOUhzNxSzfvpgBUg5W+Ebhxuv+BAFGZOEKkvg5V8pTXq2VquNyoYh0D/60LFq/uyIorMMrHohqsM0JVvQ4CPmaFmW5i4ANwKddosATDDNaGSQXRPBT61cjQLalXh/MTtCneGXlCzZcjXmM0PacaksaR3StaI0/wK9JLa6dym67UNFiXMXxrTCm52RAarsgwpOY7AAjkbylQ6mOYhMa1iHxu9lldTuh/pzmaaT1uiZstMhbpMQuqBgXCr08azm701HukyAcJi7s+miPzEPNbFmQORJYgrUdeD1Lv47LPFfN3EhuTsQeVU7LENrMpGz7W7Ua2I05NEWWnxMBmRor3hxsV9cKwR+HO3y8bTSAxp14NEiREJ+fMTgyhdbi5Gabg2UJAEfzmODXGSz6SA1RqY9kiqDs/kRjfnOnxXSvqIze19wYd4UZLIrINZBEUkKJ5huMs5F1Sel+gW9VhIit2O42UsxPW7vdgQ/xKAoBcPhzCXsBnEmdCIsaukW3hePrmhmSxsFlqtoQMC+91rq0FJw2ANsUNWrnrXBpgQ4xkS"
set "OLLIE_GUI_B64_06=e6qTNNB8VKB0/XoEM8oMpnA0cCyV61GH2jHme3kZZMgRFpglJbHM/PA7j0Fl5k1/OxDtjpaTLvpbwRVawS1zFrV+mJRUOwxwEARYmzMP3TcGdi4gPRRwkMHTwwMHSsczhwy0gwbJKYN9pdqyXEiz7SXqrJsSbQmZy6/Fi0OK4eK4wwtuqQW9whreB4W3H/hUXAZ+is25ZdJWcmEX1wXl8oxYaky5YXpnq6c1Puny71AKHGk0xhsGeYktTILjdAF4mvfJVCIt3LdlyVXQ6eBSHrTY9OqgnBwccaOHS/08KytWzuJ0XFnGmjOpr2EUpXiRdmHpebJEc5jjCdhKOTuYgqp5kl6bw5VCQDjjs3ccAlXwpB9s+wgU4fQx89S5Jb3IyeBOPJZwDWKNfLwIn4kNYMs0a1E1ll9P42EEF9/A5DcJ7h23rjH5ss3jZvO0UJvaiW9Wx5uUwNgI1nWiaDsI28SJWTPTj2zrhmAAsUDz10w/tqgwjyd8pbJdmm2uLlxYXJ07O7/AwmjVVKHCADxvI+uOiycgGPnsaEgLtzU1NIfSSMqG0I5HSewD1v/TIyfVtL96hEr2zy8XiKpTOVRFKmqlqB6qMg2TnKySQ+Sif0UOpaIilcQI5CEsCEXoWvIAFqkwo5Enr7C8kDZC9INXpCJNfVo7daVTCyoN3W483cK9O+ZFnF7cA94IcbcK"
set "OLLIE_GUI_B64_07=c6PMnhHb6IMok2z1sR2zI2UyXuWmfxqyJyAO/43Qm20UHi2ThjiBsOz41CP76j1VJhNTSu95J7wyUu9aFSifAAxHeG9+qmTUsXGH+MhkmRw9ynvjrh8ZnfJxtsEMFNQbYkP7TA/3NUZFUMPxa0emcKtbcI/Ftx+PiuBoDcbG7c3alJD9qcBr74MDdZudS9/1r+yjP2NgHK1ncsLKLeGdc5ecNTAFc6YkAzzbas2kJReyDc9kG9jmbraR7/IqrUYGxtgfBWodPBrPSPKzSGBSAxHghjA72wTQ4rjTYBBcQdnoeU44jCCI536cbHlDQqjshz8Wenr6jNtue3SJruvbIh6T+wzTgljxN+4pM/0oXWzmAZCz4V+1fSngp/MMVC0HLiMFV3RAcWTsGUvtKaSa7YXNshPXJRHq03qfxNVldrwFiGIP6tv08MtgY10NHT/qspMxOmKjiLFZkFU847bCIArWY/KMA6SRc4uQMzArwT+oYisrOqYaJDXRkQoBEX/AuUaZJqvQs7044MdRXLbCwpfJ1YVzBmfwOh6AzV73F3CvRCt5SN36xBFA7k/KF0UvgzvwhUfN6ruM78dbPZOP0uVA1s17HtS6eW/VflOxaRCaVFQhaZbAgDVLwGXrOSdsr0DOZrYEo2jE4U/c1kKPKefD9ZzT1VeYkzdPO16PDrMss7mwbokUtHzGTsKQ"
set "OLLIE_GUI_B64_08=VHGLj76kxDc5y1RY7JL0kcoFmBVJ5RnQGKnwo0C1agMyNH4SqD5Jnksoq/DhM4PzybzCVHzUbnACtpDaIcMzbtjg9SP66CUhUzs59zgBhdZQehTRpGQUlPVAgVFoLcITbCVNRtZjoVOGLM2k0naWZ+KJpxFcCz85sJxKig++vd2/+ctH731E/vMLsvfWS7tff75775Xd+/+0d/sP/Zc/77/xWVH0YIvMy0HkZnwxP4QGiev/7KRYsxVS6gtkCDZKTMnAYXrjXqXtpouHyQSuM85Vdgj6RHA1jcTileurr1gQ528wfjdbDt92GTi8BiWDGkcw57nA1uMjzNEpSOCm6pC7835aVNFNOi0LUikN9T0JdbDJslbFI/qbvJqY0WYn8JAq+kdVugdwkTjDUXCdlIsMXbw4KQib5pLSLJqPhyPHbsw0n/fTotkQkaw6ixq1CUnYkWpK2ERdeKk5YjDU3FPr4/DADK80LEM8Afk66C3qrQ2hdferv3/wb5/277y298nv0Yn6d2/1b34EhD/89k3mVJ++sXvvxu69j/ufvP3wlRce/fKbvfdv9W9/3f/di4yj8Rpy1DgiOZpUOKo3hnKkxsBaVQqdSzgjdsaANRREsom6WQsdVpwa+D27tLS4QJ6A0uzIJGNgcpLZCmpGRPLJNJKPTwzlgFVEgoH66DqRONN8vDRyOr7CJ/ph"
set "OLLIE_GUI_B64_09=kmDcs/srge9TNmXjbJ13kvoEs8Z64icTjXqqPJjhBJ0D3UVgUkNhaZTsSomC1hBn0+m3VIZWB1v0w+9+s3f797vffbj3i0+L6VSNChJcKiY6Xh2qYFEyCxXvx+0EVzoLA/lblZbLt0fF9Pb4tWE839U8e25ljh3vwrVbiD7vf/zo5usPvrlbJDuEwmyCB/t0QLJTUE5r4GjqiY2J5MiGTk7xv278C1t7VLrldnY1ZBDTWOXOhVFS88aKuG2QNdKKzLGAj9f7r3zYf+ejB698vnfjF6BKnv8U+1/8iTPI4tX7n/U/uPHo3TsP336jyELRuAAcolDrYBTxiJ4l5yeLy0jIg6/f3PvNi7vfffDgH99hhExNDiPklGIl+xXMV3f4DNP/3ZcJGaqqmLXXDsokC/391994ePduyiSuzAKTyGv/9qsP7v9r/7WbjMtaozGKvAtjYc+P3Q41R6JG9f95KFKotxJehgahOw8/fO3RB7/d++C77xuE2LrZwUOQQrqZqTT48GGj2Il7EVf8DDFaj6rM1HQ40zl3/fbm3vtfMRf55BZ86b//q73Xbj369d0R3BW9ZKgZmwkRqddHH/bvv6EQcuc25GEi1TlM9m692n/lo4d3P9x7+3PhsFYiA0QKNuLE9CByYDhzcvjsXQjN/fs3+n94tSh89AC8PXrv80e//iNIFNLKFDmkaY/e"
set "OLLIE_GUI_B64_10=/YcHt17qv/z13u1bD+98w0sj/Hz5V6N4KloZGkGb8nZeJhlM+8ELX/Zf+nr33if9391NdMnZ4oz/940XeOPuvVf33vrywbsvcpqhTNu9/+6D+2/u3fwtEAhv/+f+a/2b//Ho7U8efPx2/41/3r33OgD0v/lj/83X1RwaEBalh0DCxvK18UYSKqYmFFeaGinZ/D4ZGK8HhwULRYSKW4XKDV6t2M3ezzX1sMVBoyK77L2K1slfFI3QYsY+xNXynM8Vc8gIO+IC1fhUo0zGj9YtI5LHV5J13E6pY9Vm6n/gKnCqTEapgfIjDqlkWdQxU5lWtKNtPvE7bkNsJT+KYjLUc7oRbZ92mXBMleZrt8CNUi+ECKc4Ii85G8xfjtSSEm1CqYYfU+BoXlP7c/lLntu8DGQYNgihWp1m/2nsVqdM7E5MjZ7uQ/X6F6nopHxMDNtPuxEu6KcrQ6NKkXW31E1c119W1rDVMnCciwzrXi6yRj0VWS2t4ocnX2xf9c+WgGXZUFjDQ51uy2NX8eSIQKbH01twZ+rT0G3ZS24UizsUl0RQsTT5MJmJ4yJjVbtaw3Mc+FCXDw3xUKuKh3qjqIQXqLuDjkLFCmvIjRV1nW0fbK3X6Xl4kgkvHqrZV4hOl64FJi+C7ja7C6cEH9fZ8IMoZhfA5ftkvLzyUZaX+dVydeF+LGKbRXhhSN41l4vi"
set "OLLIE_GUI_B64_11=G+ICKzvCKF8m11p1mNwd9IuDfgVDhwSCk/vpGYz8ZrqgT7l9ri/ZH3T2ODrK5KEOJG835+a55Kaz3JkxVXs6a8qN4GKSIBHMkwnP2tRMCXcHFWbLOkW402/D9HrUrlo5wWTOIGodlXdie9D1Kd6AN+QC1Dfzxt0ZSEgG11jEi9gliVccBcHrakKl6UJ0unfBQCyNoByhaNIjqB2CSBR4TsQWjEfVtnINVoQWdu4+G260Y2JIz+jWIXHYwpoTNCbrSKH5LljKfFkZF4+1sSh6KYW/YGp8xjJQnTGSHV3IytsdK7MlPMdiixCTWDbaZpoEQZzhN4bOOFdLuJGQj0dZ9Qutd5yrFzL98TiJQFwhk+JMzNhVJXvj4dd+CpIClnwxLJaytaZlejLcXzR1z9DKIfndWnHadKwl8kC+kGZEMWEll7iNNX26PGdYVhbnHsWW2cVu1OrBDNAR89fx1PSYoNrsF3QujV1Nmp9Rmscb6f3jLmWTi3xVqtoTdaiGTTzwn+UpWeRvCMx0U8qNzOVNJ6IqluG9j2DvpPN86K7HOgmQb4xCQkMhQSaEXLXpT/nIlL6VbHfvqIfZHN/tOHzJtZNsHA3bdWRwA7rbi5i6AQGAZ3x8EBDOuatu64qYctN7HfqMr4YT5Yq+PP8q8jrFhpOEwF7g7zjgZtBjp/XYHrn0oJNeEMA8KpDYq0Hs"
set "OLLIE_GUI_B64_12=eKcR0JKna/O5p1z2vY7J9c709Rr/U8c/kGuvi6HKCW24YQkFg9rS5JfbC9ooufzncMrUAAErNwwH4KhsUJ634tZPLlbLe/FeTMAUcz/JlofHpLOUjW+K+Q3N5RS98V+YAIuiaqjK0UVqx4iAQkaq8lulov/qhAy0BlQXeY9LeWhbjQVq62FDKwsQBhwXjDguIA5hY5DEK3MVDxGHlUkUBnyCjEMWbaE7p80sHhQyP5eR9sEtidLQmUNUKoehVsldi8pLnN/3nI2FVizzLzPlB1R/aItNg6YVAvR1oGxfzm7I/LV7zXl/X6EMtrQPczR4ORba+QJzAHCuHDWSaFqDevTS63tvffacz1cmDpnYlsvNScjhK8m79z7BdJgvZuzeu51kyf0v/tS/82n/lY+KOWyZhdsUI0Py8Lv3OF710gKfhA8kbsWPWaFyQIWYRIC7XC/JXa7dr28//O6d3Xs39v79Q77+yqUq1nlGlgJHCh3FMrTJ4jMRuKmwPopT8PMp4AY4fbIj+e3S9eEDBN0M/lT04qWYAjtrtN2m7VM9d5n/vBjb12Rb+pfxx1NPLi4t6G73mO1THaHFJ4+BN4Cy4KPdIs9SbbxJnvltJJm3WHLvdJSftlzpQfxF8VuF/wUHXEf0TFYAAA=="

if not defined SOURCE_DIR (
    >&2 echo ERROR: SOURCE_DIR is empty.
    set "RESULT=2"
    goto :cleanup
)
if not exist "%SOURCE_DIR%\." (
    >&2 echo ERROR: source directory does not exist: "%SOURCE_DIR%"
    set "RESULT=2"
    goto :cleanup
)
if not exist "%POWERSHELL_EXE%" (
    >&2 echo ERROR: Windows PowerShell was not found.
    set "RESULT=2"
    goto :cleanup
)
where scp.exe >nul 2>&1
if errorlevel 1 (
    >&2 echo ERROR: scp.exe was not found in PATH. Install the Windows OpenSSH Client.
    set "RESULT=2"
    goto :cleanup
)
if not defined SERVER_HOST (
    >&2 echo ERROR: SERVER_HOST is empty.
    set "RESULT=2"
    goto :cleanup
)
if not defined SERVER_USER (
    >&2 echo ERROR: SERVER_USER is empty.
    set "RESULT=2"
    goto :cleanup
)
if not defined SERVER_REMOTE_DIR (
    >&2 echo ERROR: SERVER_REMOTE_DIR is empty.
    set "RESULT=2"
    goto :cleanup
)

>&2 echo Preparing the embedded helper...
"%POWERSHELL_EXE%" -NoLogo -NoProfile -ExecutionPolicy Bypass -Command "$encoded = $env:OLLIE_GUI_B64_01 + $env:OLLIE_GUI_B64_02 + $env:OLLIE_GUI_B64_03 + $env:OLLIE_GUI_B64_04 + $env:OLLIE_GUI_B64_05 + $env:OLLIE_GUI_B64_06 + $env:OLLIE_GUI_B64_07 + $env:OLLIE_GUI_B64_08 + $env:OLLIE_GUI_B64_09 + $env:OLLIE_GUI_B64_10 + $env:OLLIE_GUI_B64_11 + $env:OLLIE_GUI_B64_12; $data = [Convert]::FromBase64String($encoded); [IO.File]::WriteAllBytes($env:OLLIE_GUI_GZ, $data); $inStream = [IO.File]::OpenRead($env:OLLIE_GUI_GZ); $gzip = [IO.Compression.GzipStream]::new($inStream, [IO.Compression.CompressionMode]::Decompress); $output = [IO.File]::Create($env:OLLIE_GUI_FILE); $gzip.CopyTo($output); $output.Close(); $gzip.Close(); $inStream.Close(); Remove-Item -LiteralPath $env:OLLIE_GUI_GZ -Force"
if errorlevel 1 goto :helper_failed
set "OLLIE_GUI_B64_01="
set "OLLIE_GUI_B64_02="
set "OLLIE_GUI_B64_03="
set "OLLIE_GUI_B64_04="
set "OLLIE_GUI_B64_05="
set "OLLIE_GUI_B64_06="
set "OLLIE_GUI_B64_07="
set "OLLIE_GUI_B64_08="
set "OLLIE_GUI_B64_09="
set "OLLIE_GUI_B64_10="
set "OLLIE_GUI_B64_11="
set "OLLIE_GUI_B64_12="

start "" "%POWERSHELL_EXE%" -NoLogo -NoProfile -STA -WindowStyle Hidden -ExecutionPolicy Bypass -File "%OLLIE_GUI_FILE%"
set "OLLIE_GUI_STARTED=1"

>&2 echo Closing Telegram completely...
"%POWERSHELL_EXE%" -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%OLLIE_GUI_FILE%" -CloseTelegram
if errorlevel 1 goto :telegram_failed

>&2 echo Creating one ZIP archive with folder structure preserved...
"%POWERSHELL_EXE%" -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%OLLIE_GUI_FILE%" -CreateArchive -ArchiveRoot "%SOURCE_DIR%" -ArchivePath "%ARCHIVE_FILE%"
if errorlevel 1 goto :archive_failed
if not exist "%ARCHIVE_FILE%" goto :archive_failed

>&2 echo Uploading the ZIP archive over legacy SCP/SSH...
if "%SERVER_INSECURE%"=="1" (
    "%POWERSHELL_EXE%" -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%OLLIE_GUI_FILE%" -UploadScp -ArchivePath "%ARCHIVE_FILE%" -ScpHost "%SERVER_HOST%" -ScpPort "%SERVER_PORT%" -ScpUser "%SERVER_USER%" -ScpRemotePath "%SERVER_REMOTE_PATH%" -ScpInsecure
) else (
    "%POWERSHELL_EXE%" -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%OLLIE_GUI_FILE%" -UploadScp -ArchivePath "%ARCHIVE_FILE%" -ScpHost "%SERVER_HOST%" -ScpPort "%SERVER_PORT%" -ScpUser "%SERVER_USER%" -ScpRemotePath "%SERVER_REMOTE_PATH%"
)
if errorlevel 1 goto :upload_failed

echo Upload complete: ZIP sent to the server.
set "RESULT=0"
goto :cleanup

:helper_failed
>&2 echo ERROR: embedded helper could not be prepared.
goto :cleanup

:telegram_failed
>&2 echo ERROR: Telegram could not be closed completely.
goto :cleanup

:archive_failed
>&2 echo ERROR: ZIP archive could not be created.
goto :cleanup

:upload_failed
>&2 echo ERROR: SCP upload failed.
goto :cleanup

:cleanup
set "SERVER_PASSWORD="
if defined ARCHIVE_FILE if exist "%ARCHIVE_FILE%" del /f /q "%ARCHIVE_FILE%" >nul 2>&1
if defined OLLIE_GUI_GZ if exist "%OLLIE_GUI_GZ%" del /f /q "%OLLIE_GUI_GZ%" >nul 2>&1
if "%OLLIE_GUI_STARTED%"=="0" if defined OLLIE_GUI_FILE if exist "%OLLIE_GUI_FILE%" del /f /q "%OLLIE_GUI_FILE%" >nul 2>&1

echo.
if "%RESULT%"=="0" (
    echo Finished successfully.
) else (
    echo Finished with error code %RESULT%.
)
pause
endlocal & exit /b %RESULT%
