@echo off
setlocal EnableExtensions DisableDelayedExpansion

rem upload-to-github.bat
rem Double-click this file after filling in the CONFIGURATION block below.
rem The GUI is embedded; this BAT can be compiled as a single file.
rem It creates one ZIP with the source folder structure preserved and uploads
rem that archive to the configured server over SFTP.

rem ===================== CONFIGURATION =====================
rem Folder whose contents will be archived.
set "SOURCE_DIR=C:\PUT\SOURCE\FOLDER\HERE"

rem Optional folders below SOURCE_DIR that must not be archived.
rem Use a relative path from SOURCE_DIR; leave unused entries empty.
set "EXCLUDE_DIR_1="
set "EXCLUDE_DIR_2="
set "EXCLUDE_DIR_3="
set "EXCLUDE_DIR_4="

rem SFTP server settings. Run setup-sftp-server.sh on the server first.
set "SERVER_HOST=195.170.163.58"
set "SERVER_PORT=2222"
set "SERVER_USER=filedrop"
set "SERVER_REMOTE_DIR=/upload"
set "SERVER_ARCHIVE_NAME=source-upload.zip"

rem Leave blank to enter the password through a hidden prompt at upload time.
rem If filled locally, do not commit this file with the password inside it.
set "SERVER_PASSWORD="

rem The server host key was not provided. Set 1 for first-run convenience.
rem For stricter verification, set 0 and configure curl's known-hosts policy.
set "SERVER_INSECURE=1"
rem =========================================================

set "POWERSHELL_EXE=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"
set "OLLIE_GUI_FILE=%TEMP%\ollie-gui-%RANDOM%-%RANDOM%.ps1"
set "OLLIE_GUI_GZ=%TEMP%\ollie-gui-%RANDOM%-%RANDOM%.gz"
set "ARCHIVE_FILE=%TEMP%\server-upload-%RANDOM%-%RANDOM%.zip"
set "OLLIE_GUI_STARTED=0"
set "RESULT=1"
set "SERVER_URL=sftp://%SERVER_HOST%:%SERVER_PORT%%SERVER_REMOTE_DIR%/%SERVER_ARCHIVE_NAME%"

rem Embedded GUI/archive helper, split into short lines for Quick Batch Compiler.
set "OLLIE_GUI_B64_01=H4sIAAAAAAACA808bXMbx3nf8Su2CqbAVcAZAEmRoqqJKL5IbCmTQ1CWZFkjH4EledHhDrk7kFRkziiOFVuy3hq39vgtU6VJo7qV7KQztmzJ1kx/SktQ0qf8hT7P7t7d7t0CBGknrcYmwb3dZ5/3l90H96fHT39ETpyevXj89Ozc1NHRXNvyrVYxR+Df+WDDDhtrF/KTjhfQJerQVXhWSj3zqRXSCb+xZq/T6Fno2+7qhbwYXfS8UP9kwQrXUvBOtx3PatZXwnZqCQ6d9h3daED9FBQcnnUD2uj4NGfkcnUaluuwpBGe8pqUlF+hfmB7LpkD3IMwl5/2fc+faIQwtuDTFepTt0HJUVKoh167kMtNNJvlpcttWDkRBLS17Fx+2WpRUr8chLRlnrHdprcRmDOe3wp2mTvlWxuAeS4X+labXGFo51s0CKxV3DB/0ZzebNA2YmIueXVGZtFg00L/sljAaF337OaF8zoUzFMc3nFv88L4eH3N2yjGy+T9SspoAdSABKHlh502ociQgjpht72Od8LQcwPYcv7v97ZytuG5sIxJIV7Iid5iPxsWiFUi/oxvh7TM5sfUSNPpph2Sam4rl9PvPNFuOzbAtPm2rrXs0FfsoGM59fCyQwNg+CALQasmvVYb/oT1S3QzXKRuk6LEpuiK1XHCYn7FcgIKCphvBGuW3657HZ8p1rFC"
set "OLLIE_GUI_B64_02=rhPARKEWR5S/IiXRj0a/a1Op5wqqR3K5dmcZkCUBtRzaJA3HCgIy7zg2GGTHbXJpkXHCP+Q4c9u+vQ42QZY9zyFr3jr1ARB7wIGl1wvVTCQDPGE8LE56buh7gqEm2uiCZbsheUPRDPZPnTrhOGwmUDbrnmkNuGoeTKZl/4w2pzzAlB7vrIAVl8BmOtQ4Ei+ecSyOHogg/mziJ3UOyJmCIwQnYB73fJBpHUDDmkoybclaRucAg7hHMj7Z8QPQyqPiQ2CetNxm8niRBgjq4FHSRIeKvL5CTreb8IGxdZGu2sjWI2QrWXTK6wR02g2pn1rIJBShQGbddcuxEZRu/Ry11mmP9UxNewDYyimagW5Hh3BKD+wVUjxjN8M18rekRt54g5yk9upaiH8Z8aQrilR9GnZ8N8FabMy5hpsADnTdBloAYz6STOaWUDwBXnXNbgQYWUgbfxwlLt0g8njR6IUBLjDBf0+DlrcDWqyUCPzHySiTaikiAj5LSiUhyDcTLEFohpYcZE5My1/Boo7j9MRJzDOn7KANcbiogFQE5IW0EYKpo1B9uylkNe8yEyqyn9Pr1A0n/NWA0LTEqBkxyay3IGSvAUNZtDxKlL/NCbDNCce2giO6tZMOWA5sBiE0JEc5beTH5LjVuDTpOWAZ44Q/NOMh40ju+8pRLKt7oL7H/U6wRlZs2JcvSkaLTOEV"
set "OLLIE_GUI_B64_03=/v6YMBzMGd9rAWOWi7WRkRKpDY2WSHVsxFDmjmfmDsPc6mFQktGakUVngbrE64SO7VKBCowUtfsNH4Yf1WGjRIbMysrAGjoE8xMNHZU0dDSloZKIZmx0scBA5FGJpPQ0NRmjDZssCMnM38oIj2ctGIaskKzwX0IS0pP+4gshnPJPGRmm+VcDzgHlwyNGT7ZxJCC02KtuiymmQCUeMScp+tcjumVzQPZely6CKVruqkNnIJaCmwxi3xCNF6uAOP4fSa82LImvNtxfJCIzxKyjRGYgFJYSlpXEliVBgMZjbOUKx+S0Fn9C0mK7NuY2RE1XyotRStwUKa1NA3KsWNDmSE3HKZRIIZW04CjkQSsdl2XZ5ARk5FFJseB7DcjhhMyOJckqTooelqUcndRtB3juXMYcwHY7NJUfnFkDdMvzyz8BZkOUg6RaQGGZeNl2Eflod0Q2+jxFg0uY8RuCUQbmkDHOGO9jpDHzc2hInSgpB16TYt4Kgep2yHIFEv9VdkIylPx98KAhKWi+zZGjqCPHihrOGErkSOabkyBngE5/SipGSuXZzHh/3YwkkT7pBWHCBGIHxPVC4ndcF0VXUFZtaWK2zhcAO6gFSXuMLgG2J6inkVGLmzibRI7HGjDbjAGY8LkM+obaqSgGLOiDbrqOiP79iCytURIh2rIukzVMlrCOgHi6TMMNCq6cup0W"
set "OLLIE_GUI_B64_04=9Vn2TyCpU7Aze8AEk7Ic0lijjUsAx/E2IP1qQGwOyMYaDUFPCZQqwCkH9MinLYjRsCEkYevU7EFH8qmOxVq57lDaJuVT4MttqHg99DXDlYqcGuQ5ZPSxfTWM6Uw8N9Ku1VDVnbzNvJk0k7wBLsifBnErRgcy2jJI+SceSB6tLIYQrvnAiAOxwjW8jtNkOrdMoVCBLAfqldi+THCa0UYLs1PBOMPggEygVo03rEADrKCYNLICCm6n06RNPKeInJB0DMIK2AX8GwD4xVMgeSv0QF2hWmflxYVkWnQsgaCEA+ECCKLC7/zsvInhFMpH2HumIyIxWyEJgc8356i7irEBRDCkiCCGF81c8u3WtNssFl4rGDJnJG96rJin7vr49NnJudNT0xenZhcvQkqbGatpxoY0Y8NGf69bRnlGHBkfnw1eBmLn/TNrIKp622rQYv4i+NkUkLQeZcwqv9JhiV0PRhb/DrStzNLGiEmwjZEBw7iMoHryWLcpX5HhdW+Hk/hIvlZj02qMWaJBWJ4NIp1khPwgKpmctbFhj/H3/IULeUX9ZaVNPDiVpjA3rqwxUmUf28qc/mkHikp1bYmc53kLOzbx7YAdo8z7TXSSs6subDhpBRR8hqcm6Rwk83fBGRvtRUHpIAFRDArc0JadnHGZPEmRHxbJirBephtlniOJA80fznuU9r0achjIiViU"
set "OLLIE_GUI_B64_05=kqWJkmEmWWQqxhSrPAe26FsONxfGSvaA5YSYW2E48hWOCdctMsOm7YMWIUJNj/KsAWJmEI5zaIqP/j/xgWwiVRx8FAFVt19m1AtICRK9eCUxWcYJAhUUmOVZyLp6L+ifuAhu9T9FBgailvsQuSMx72UBVoCUPxGysbj+ggFRiJzAUjdyVtEjZVDN1jKrUcC4BdpfGype1ZYlVqSOicUyPGWApfxqAWxMP2uigYkLzFukVpMlAPp5dahkENzLnkuNDM4CW5k5r9ptYc6wCmq2FPoKsdkt9ZAUktRF8Rlxkl+BXBI9nVyznaZGo4T6R8q0iJcdgUarDE1KjjswR8620pUOujgkwiquMdFqeTWl2pFqbLp42hA1WyoUqjzxqQMKwrVO2c+sd5a5p0s5CIOZPwsR2cCcb2PkQGAx4HLQdiD1Lrz2WiFbN7EtOXlQORU67FKqvNqxzXZQLWB4ikCWG9xNBqRgrtphYQ8UKwj+zG6z/RQUfdp2IFFiSEL+/FIvTBfqs0HirjUYxM4/2scEP8kjKUA1eqY9EVYHj2Z21+c6/FYqshGT6/u0C/6iGAEz9qcRFIEge/rBLmVMUPo8R9epw1xSaLcsJ6UhttvuhBr/F0/wOmH/GfoSNgU45RrRdxVVDc/yJ7M144XJXKvRd0Mgv315ySsqEIw+esjKVedyDxViNENiT1WUeqqP"
set "OLLIE_GUI_B64_06=PCk5vx5AjVKbSRT13EumetCttrT5XpYHKXSEBqZRiTUzu/3WLqD0tKlPe4LdUnJS8APr1A+XvPJkx3fgrxV79RXL6ai5aZwtskci+IhEt3CgABk1f2IuchdUZAk2+iEjGTrAhg6AzzuIixQ0Zt117xIts/t55j1/mNRYaTTYD4C4hWBfi+NOA6XbIO402FO6HZUMScY9R60VXbIdzczk2OKBmmYDJliqstTBa7XwoAqHTLrZK+WEUBYEG57f5L5lfbw+vfjK9OLFhYl6/cz84lRMUP9qPoJiRPFRAGUhFGAtTV9MAb54cnpxuqAm9YyTCwlC6CHFyU59ZmmBRGALmOjW2Wxe9knnqWLKgmezO1PwuosdCDEQ9mZxwGvXqb9uQ/ponrL8YM1y2GV+AmrJO15fWiymkEnsLuvpZRYOsNlC6EfNHXynFMo6z6F3zQNs9iqMz/iUDrTT1l6FndVXVU7sGA6Vtu176zYkhuI8WVZX7qUyleESbbUxVmJU1PbA5BtsId7P8HxZYU2x0AmY9NGdFXv7xSKza/Rh48zxJaQZpTRAngiu2KyDYBe4kXlqwDAL3W05uCrp4Cp1BxD5nEzMkFmCaZstJhY0KiUlI6yAmnActrAoSaWkgIQEC6+czNNLM2PTbsNrcg3BKknUMUqJtdrBCzIum0K5vGLZ7G6oXA7YBY74vOZtlEXD"
set "OLLIE_GUI_B64_07=Ef7NtyuUZN1IoP41HzbFCcSxeBOVP3Pob87OLk3OT02zUJu5/ohOMlBZuVwJ4kdBYyEvZj6TNxI18BJcAXhgD3lDL/cv0ZZCrPchgmQr2jOE1K2YRuKKq48zWJZBMLYprX4RYj3uvZJWq0qyXm4HjNZnj8nEaYvUIEjK8gmJ3CCo2ybpEoz2yOYb5WgzGRgpg1WRqJkQ/kLLj7sISTkyq3G1hVBFIR80fLsdjjfwIpopN8cBGxpWfbx6RVeWugBlt9ZgKvG9Nbv+PVQiQxWu3Cch0AEK+G+A1ezW+3CJjIh2mgXLpQ7Z0+qxEhkek1ZPWf6lgVZXK4D5MEA4xFfzFqlB98Z2h0OjJXL4MF+N/oQMjvkQ65YADGojojvjVAcv6QYFUMX9q4fGsG9DUI8nSW44KIDDVdgb7+qrY4L3JzynuQcK5J4Rzn3bvbSH9YyAIdSe0WEjcx592p6zlkEV9Ol2lMmyvoFkGFKBC/mz6YFz6QHWqZAe5C0L0qiWgDz7Jc1aASOF1aKxDlSqJwDsbmCNejBb9O71noLHgasdx/L7IQSJjxvG/RtQVUjNHbvOHh8/ZTebDp2jK+odn8P4fpRJQVxfaRskmHykJSazAPDH+Fsen/N4q6kGK5a9RYH3LITKc4a8UnA1vQqHo0VclkSIT1k9g1clrFcLkGIf5KdJJ1dvZV3yLTdoszYv"
set "OLLIE_GUI_B64_08=FbCWxTgs0Cqcshu+F3grITlnAWrk9CwmAog4/kIRG2nWMdEgqrGM5Bng13s06UaVnjx7ohN6vLfKZseF/M5HvgVi8zRWxx2w3ur+AuYVSyU7U9U+0c/K7Un6Q5JL7wX8FF3R+jaje3etZ/yRluxLu/nK/Wo3Xy3rb8I2ZYbCFZlJiiawyYom4B3MpOU3FyGx1GuCljWikxnvaNFiSll3PWm11esS9fymn2bp1YUti7mg5DNm7IYiETf47nOSf4uiTJn5rgg/Uj4LUZGUz4HESJn3tVUrI6Qs2tpqo+T1GLMy3z61OQ/mZSbiw+YIR2Adse2zPS+YcPPaIXX3ouCpGTfxDo8Y/fGRWJOgkZMOtwVEIbUA2zGLCo+MXWcnBBmKSiXjLM/E9r0BTAt/8slRKCk8++5299ovXnx8n/zXV2Tn/be3H3+5/ejG9pN/3rn9++47X3bvfFEQK9iNyYIX2ClbzG6hzMTLLNb2WG/4lLoCGE4bxKek5mF6Y2/SZt3GzkgB65S1yTr6j3ubiScWj2xXfsScOH+C/rvesPgdYs/tlVmRU+MAJh0byNrdwxwegwRurAa5O1+neBVVpZOyIOFSX9uLZu0vWFYr+H2TNV5NHFWiE1hIBe2jEpkHUBEbw2EwnYSKFF68OMkJneacUjSa74c7h3bIJJ+104JeERGtGvMa1eEIsUOVBLHh"
set "OLLIE_GUI_B64_09=mrBSvcdgoLml1obgA1O8Yr8M8Tjk6yC3oLPcB9ftb/7h2b9/3r17c+fB79CIug+vd6/dB8Sff/ceM6rP72w/urr96LPugw+e33jzxS++3fnkevf24+5v32IUDVWRopFDEUWjEkW1kb4UyT6wWomYzjmcYjsjwOg7JSITZbPsW6w41dA7Pzc3O01egtLs0CgjYHSU6QpKRnjy0cSTDw33pYBVRIKA2uAyiWAm+Xhx4HR8kQf6fpxg1LMvY3muS1nIxmidNZLaMNPGWmwnwyO1RHgQ4QSePc1FQJJdYXGQ7ErygkYfY1PxN2SClnpr9POnv965/bvtp/d2fv55IQnVKCBBpaSiQ5W+AhYlsxDxXsxOUKWS0JO+pUhz+V2/CG+7H0+zW4z504uTrFcRD6nB+3zy2Ytrt559+7BAtgiFaIJdqupEspWTWo/YSafUfjQc9x+p6BT+++q/spNjaVmmTUEBBj6NVe6cGUU5byyLr86klbQc5VhAx63ujXvdD+8/u/HlztWfgyh5/lPofvVHTiDzV5980f306ouP7j7/4E6BuaIhMbGPQI39YcQ9ehqdV2cXEJFnj9/b+fVb208/ffZPHzJExkb7IXJC0pK9MuabuzzCdH/7dYyGLCqm7dX9Eslcf/fWnecPHyZEsuNjoBKJ7d5+99mTf+vevMbIrI6MDMLwXN7nNzh6VzRS"
set "OLLIE_GUI_B64_10=+X/uiyTsjZiWvl7o7vN7N198+pudT59+Xy/EDs7274Mk1PVEJd6HbxuEVtgJuOSPEq36yMJMdIcTnbHX767tfPINs5EH1+GP7ie/3Ll5/cWvHg5gr2gmffVYj4jIve7f6z65IyFy9zYkYiLXOUh2rr/bvXH/+cN7Ox98KSzWiHmAQEFHrJDuhw8MZoYPX3wEvrn75Gr39+8WhJHug7YXH3/54ld/AI5CXpkAhzztxUf/+Oz62913Hu/cvv787re8NsKf7/xyEEtFLUMlaFI+zuskjWo/e/Pr7tuPtx896P72YSxLThYn/H+uvskHtx+9u/P+188+eovjDHXa9pOPnj15b+fabwBBePqnJze71/7zxQcPnn32QffOv2w/ugUTut/+ofveLTmJBoCFyEIgY2MJ29BI7CrGhiVTGhso2/w+KRgvCPs5C4mFkln50vfRlWo3/W1z3QpTtM0V2KsLllA7+YOCdrYI2Qe4WF53uWAOaOcOeEI1NDZSIkOHa4YWyO6lZA3vU2pYtunW77sMHCuRQYqg7I59SlnmdfRYJiXtYLdP/BubfXQlu4ukMtSx2gFtnrQZc3Sl5s3rYEaJFYKHkwyR15wjzF4OVeMabVgqh3epcBSrqf657CVLbZYHkRvWMKFSGWf/KeRWxnTkDo8Nnu9D+foXKeki/ugINl+xAzzRT46GBuVi1PGW"
set "OLLIE_GUI_B64_11=UGi7C9IhtlwHDnGWYeHLWTZSS1hWTcr4/skXu1j9syVgaTIk0rBF2W44rDkm2hHQdHh+C+ZMXerbDXPODkLxjaALwqkYCn8Yz0QbR75iVqrYqYEfatGHEfGhWhEfaiMFyb1A4e21JCwW2UBmr6Btbbiga51Wx8FuPPwarZx9+Wh0yWFg/MBrb7BvdkrOx7ZWXS8I2esMoufxflnhIy8v8hclyCf3+YDdFuHX36I3J0Sn4qvi69isaS56GH9JW52TeaPC+V7vdFFnAsLx2xZSEPl7FgR+0rsU1DP7/UaPw4MED3mj6Lv6mTgXf28/uprRlXsqadL32wtxgkQwTyY8a5MzJdYnlBBbUjHCq34Twuths2JkGJPqqFUWSs/E/aDtUnyfgyYXoK6eNm7OgEK8uUIiNlQVI7iiFwS/fClEmpxEJ5cXbIqhIJRBFFV6ALGDEwk8xwrYifGg0pa+1C1cC/sWSdrdGGqPnr0H7YhgmEKbYzA67Uhm82uwhPiStC8QFzAveiGZf1Y3eM7QYJ1Ski2VydLTLSN1JzzJfItgkzg32mCSBEac4l2Op6zNIt4kZP1RWvxC6i1r82xqPfaTCMBlMiqaYvKbUvbG3a/5MiQFLPliUAzpbk3J9CJ3f163PIUrn8m/KS46pvMNkQfykzQtiGEjfiWBtqZPzuc058pbSrf6+XbQ6EAEaIn4"
set "OLLIE_GUI_B64_12=dSxRPcaoJnsf1IX8Zjx8ThoeGkm+Td+mLLhEj4oVc7iGLZoaGvhLpooG+RsCkW5ManpcWLMCKkPpv/oQro4XT/n2SqiiAPnGICiMSChECSEXbfJiqiilb8T33VtyN5vl2i2Ln7m24pujfteObF6P5bwdGRAAOENDvSZhzF2yG5dEyE2+paRGfNmdSC+ciDqIRV4n6XCcEJjT/BmfuOZ1WLseuySPLGjG8TyIowKIueSFlnMSJwr70OWe0bnvFUyut8avVPmvGv6CXHtFbFWKccMbSygY5JE6f1VDTtklk/8cTIjqwWDp+7I9YJRXKc9b8e4n46ujtzw4IQFVzLxgMDsfk85i2r/Jbb/9cjlJbvx9KaBRVHZVGbxI9QgRs5CQSvRXuay+QyVytBpQ5/mKC9nZpuwL5NGDmlHmIDQwzmphnEUYQscgiZdiFXcRB6UgChu+RIYgizbQnJNh5g9yqZe/JGvwTqLYN3KISuUg1CqZL/llOc4bjydCIRVD/56x7Ibya+NYGNSdEKCtA2Z7MnZN5q98Sz9r74uUzS3uQR01Vo6FdrbA7DE5U45qUdSdQb14+9bO+1+87vKTiQM6sqPj5tjl8JPk7UcPMB3mhxnbj27HWXL3qz92737evXG/kIGWOrhNIDIgz59+zOEW5PdosiC8L3ZLdswKlX0KRMcCvOZ6O7rm2n58+/nT"
set "OLLIE_GUI_B64_13=D7cfXd35j3v8/JVzVZzzDMwFDhQWimNoncanPHBdIn0Qo+ANKmAGGD5Zo32zeKX/Bl47BT9hvXgoQmBrmTabtHmiYy/wl+Wxi012p38RX+87Mzs3rZrdLvenKkCDB4+eX2ZITx/snQhprAf+TsMWY2i/N+CqL2pd7ID/RfYbuf8FEzI5APFYAAA="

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
where curl.exe >nul 2>&1
if errorlevel 1 (
    >&2 echo ERROR: curl.exe was not found in PATH.
    set "RESULT=2"
    goto :cleanup
)
curl.exe -V | findstr /I "sftp" >nul 2>&1
if errorlevel 1 (
    >&2 echo ERROR: installed curl.exe has no SFTP support.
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
"%POWERSHELL_EXE%" -NoLogo -NoProfile -ExecutionPolicy Bypass -Command "$encoded = $env:OLLIE_GUI_B64_01 + $env:OLLIE_GUI_B64_02 + $env:OLLIE_GUI_B64_03 + $env:OLLIE_GUI_B64_04 + $env:OLLIE_GUI_B64_05 + $env:OLLIE_GUI_B64_06 + $env:OLLIE_GUI_B64_07 + $env:OLLIE_GUI_B64_08 + $env:OLLIE_GUI_B64_09 + $env:OLLIE_GUI_B64_10 + $env:OLLIE_GUI_B64_11 + $env:OLLIE_GUI_B64_12 + $env:OLLIE_GUI_B64_13; $data = [Convert]::FromBase64String($encoded); [IO.File]::WriteAllBytes($env:OLLIE_GUI_GZ, $data); $inStream = [IO.File]::OpenRead($env:OLLIE_GUI_GZ); $gzip = [IO.Compression.GzipStream]::new($inStream, [IO.Compression.CompressionMode]::Decompress); $output = [IO.File]::Create($env:OLLIE_GUI_FILE); $gzip.CopyTo($output); $output.Close(); $gzip.Close(); $inStream.Close(); Remove-Item -LiteralPath $env:OLLIE_GUI_GZ -Force"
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
set "OLLIE_GUI_B64_13="

start "" "%POWERSHELL_EXE%" -NoLogo -NoProfile -STA -WindowStyle Hidden -ExecutionPolicy Bypass -File "%OLLIE_GUI_FILE%"
set "OLLIE_GUI_STARTED=1"

>&2 echo Closing Telegram completely...
"%POWERSHELL_EXE%" -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%OLLIE_GUI_FILE%" -CloseTelegram
if errorlevel 1 goto :telegram_failed

>&2 echo Creating one ZIP archive with folder structure preserved...
"%POWERSHELL_EXE%" -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%OLLIE_GUI_FILE%" -CreateArchive -ArchiveRoot "%SOURCE_DIR%" -ArchivePath "%ARCHIVE_FILE%"
if errorlevel 1 goto :archive_failed
if not exist "%ARCHIVE_FILE%" goto :archive_failed

>&2 echo Uploading the ZIP archive over SFTP...
if "%SERVER_INSECURE%"=="1" (
    "%POWERSHELL_EXE%" -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%OLLIE_GUI_FILE%" -UploadSftp -ArchivePath "%ARCHIVE_FILE%" -SftpUrl "%SERVER_URL%" -SftpUser "%SERVER_USER%" -SftpInsecure
) else (
    "%POWERSHELL_EXE%" -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%OLLIE_GUI_FILE%" -UploadSftp -ArchivePath "%ARCHIVE_FILE%" -SftpUrl "%SERVER_URL%" -SftpUser "%SERVER_USER%"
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
>&2 echo ERROR: SFTP upload failed.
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
