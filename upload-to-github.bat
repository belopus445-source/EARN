@echo off
setlocal EnableExtensions DisableDelayedExpansion

rem upload-to-github.bat
rem Double-click this file after filling in the CONFIGURATION block below.
rem The GUI is embedded; this BAT can be compiled as a single file.
rem It closes programs holding source files, copies the configured folder into
rem a GitHub repository, creates one commit, pushes it to the configured branch,
rem and pauses before closing.

rem ===================== CONFIGURATION =====================
rem Folder whose contents will be uploaded.
set "SOURCE_DIR=C:\PUT\SOURCE\FOLDER\HERE"

rem Use owner/repository or a full HTTPS GitHub URL.
set "REPO_INPUT=owner/repository"
rem Every upload goes to this branch; it is created remotely when absent.
set "BRANCH=bob"
set "COMMIT_MESSAGE=Upload files from configured folder"

rem Paste the token here. Required permissions: Contents read and write.
set "GITHUB_TOKEN=PASTE_YOUR_GITHUB_TOKEN_HERE"
rem =========================================================

rem The GUI is embedded as compressed Base64 as a first-run bootstrap.
rem After the first successful push, the BAT loads upload-gui.ps1 from the
rem cloned GitHub repository and keeps that copy as the source of truth.
set "POWERSHELL_EXE=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"
set "OLLIE_GUI_FILE=%TEMP%\ollie-gui-%RANDOM%-%RANDOM%.ps1"
set "OLLIE_GUI_GZ=%TEMP%\ollie-gui-%RANDOM%-%RANDOM%.gz"
set "OLLIE_GUI_FROM_REMOTE=0"
set "OLLIE_GUI_STARTED=0"
set "OLLIE_GUI_B64_01=H4sIAAAAAAACA808aXMbR3bf8Ss6CqqAiYBZHAQvRbUmKUpimZRYBGVJ4bLkIdAkZzWYwc7BIzKrtN6VbfmQlPWWXfGRije7WZcTyd5NlS1bslWVn5IQlPRp/0Le6+6Z6Z4ZgCBd2orKJsE+Xr+733vdjb88evK35NyluWvTl+bmz5yu57qGa3SKOQL/Vrxt029truZnLMej807rOnW9kujyXdPeEF1LjuMn2md3WlbQpmdNi+a0XK5J/XITulr+gtOmpPwKQDIdm8wbPvX8XH7WdR13quVD26JL16lL7RYlp0mh6TvdQi431W6Xl3e7MHPK82hnzdq9YHQoae56Pu3ol0277Wx7+lnH7XiHjD3jGtuAYS7nu0aX3GBY5zvU84wNXDB/TQfUaRcx0ZedJiOnqLFhvrsrJjBStxyzvbqShYK+wOFNOzurk5PNTWe7GE2T1ysprQUQA/F8w/WDLqHIkII64LC1pgPfd2wPlrz48tFmzrUcG6YxKUQTOdF77GfLAEWQiL/smj4ts/ERNdJwumP6pJrby+WyV57qdi0TYJp8WdtYs+grphcYVtPftagHDB9mImjVjNPpwp8wf5nu+EvUblOU2Bm6bgSWX8yvG5ZHQQHzLW/TcLtNJ3CZYr1UyAUeDBRqcUr5K1SS7Nbwd+1Mol9B9VQu1w3WAFniUcOibdKyDM8jFy3LBHsJ7DaXFpkk/EOOM7frmltgE2TNcSyy6WxRFwCxDg4sOV+oZiwZ4AnjYXHGsX3XEQzVL3nUXTRM2yevKZrB/qlDpyyLjQTK5uzLnSFnXQST6Zj/SNtnHMCUTgfrYMUlsJmAaqeiyWctg6MHIog+6/hJHQNypuCIwAno044LMm0CaJhTiYctG2voHKAR14jbZwLXA608LT54+nnDbsfdS9RDUCdPkza16Aby+ga51G3DB8bWJbphIltPkb140oITeHTW9qmbmMgkFKJA5uwtwzIRVNb8eWps0T7zmZr2AbCX"
set "OLLIE_GUI_B64_02=UzQD3U4Wwgk9MNdJ8bLZ9jfJ35Maee01cp6aG5s+/qVFg24oUnWpH7h2jLVYmHMNFwEc6JYJtADGvCUezC2heA686qbZ8hYNWLmLP04Tm24Tub2o9cMAJ+jgv2dBy7seLVZKBP7jZJRJtRQSAZ8lpZIQ5IsJliA0LZMcZE5Ey9/ApMCy+uIkxulnTK8Lm11RAakIyPFpywdTR6G6ZlvI6qLNTKjIfs5uUdufcjc8QpMSo3rIJL3ZgR11ExjKdsvTRPlbnwLbnLJMwzuVNXfGAsuBxWAL9clpThv5KZk2WtdnHAssY5LwTj1q0k7lfqwcxbSmA+o77QbeJlk3YV0+KW4tMoVX+PtTwnDQz7pOBxizVqw1GiVSq4+VSHW8oSljJ1NjR2BsdQKUZKympdFZpDZxAt8ybSpQgZZi5nojE/CjOqKVSF2vrA+toXUYH2vomKShYwkNlUQEUZHFGIg8KpGEniYG427DBgtCUuP3UsLjUQtuQ4ZP1vkvIQmpZ7D4fNhO+aeUDJP8qwHngPKRhtaXbRwJ2FrMDbvDFFOgErXoMxT966msafNA9lGnLoEpGvaGRc/CXgpu0ot8Q9herALi+H8ovdqIJL7ayGCRiMgQo44SOQtbYSlmWUksWRIEZHiMvVzhJTmsxZ8QtJi2ibENUcOV8lIYErdFSGtSj7xULGTGSG3LKpRIIRG0YCvGQS5lIeaCYUPI5g4ZDyGViaalALxQh+pzyHqn26Tultmi3nCjdAjbkGI5SvIhjGspUZKCqYiPVoDvQcufN3bBHIr818tAvt6kvwhADUzD0lblgMlj48lS55JtwohF14H1vYTrFWMx0BED5qSQQfQOSZJ+dm5+dnluYTYE1UQqlmGKup1zoNQOOoCcFNcikAR6l+zrtrONu1sljusXYDvhgof2atx+0d+kbtRRK0mRIcMUGutx4+xOF4yZxSAjcSuEdp7DgrSG1AgxP+CITr1aqVRkYoaQSonMgEZDdIqR"
set "OLLIE_GUI_B64_03=Gf+kg0hasKH1EVgoCXvdyRZXQqYhv2PBrSwYLtiRNeUVL9kdpkdtZK8+vfuKYS0D0iWCgSWSi3jVGqMCFxUfVGhJQphOHn+R0ZG+awgJQcLo+uoiEcUJRSGJv1MzAtRpGARK6AdedvcydTumDbkXMA/gyKrfnzjIT9J0sKxF2C3mdIrGr5yxrLlOF2grnnCBYr+z4aJbOnEE1WA+ApwRdW1mrUsdZl0C8zjLBv3jtHm8B3MAS8q3pS5INzY8yUqYKKYD04KsIxzzMt0NY6QXQwVGrOBdXOAd88heTMogMlgfBBGgXOCV4nauTyurrA81yUvMMWK1SUxNGBXAkMYmwXhcYfutLrq9F8u7c9SfB+YNx7FIMbqxd7lAaZu24zEuXU+NSZC4MmeXyMXAX1X9FHIL8l5MAqYyuRYt71KwFX+JGh70v1j+NDcDHzYD+wgqZbBKXMIyYMNb9F22RODNGJa1BvnDi0V91m6Hpp3GGZbmURRmc0qNUhN7Rf/wKisKwnLVemAz0jETd67TMgcYclCAlUqkjPRF/JsC2kWAB3m54+5iJZGVPmIXGZVG42ppVsW0zUqmvP6WC3PVsu34BGJNzy+zhKw8b8JyBksiCANIWAcjFusyEBtQV9OkPdPfdCEgOCECvrbpgpYiom0HQkkET3fAiCY5tBOy38670HI24CkLELYyd1HHj6uTk2B6YUeRTdT0ZddEsRULP/tZgWcDeRpSFsPIY1aqkhcyYnJyzrsAvRfdy5tAZbNrtGhR4Y5CVxb0fhgqQBQS0U9ihvBSLFaYWZ7ZhG1gDqK+BMcVjpQh7OZBeitwPfiA4ElZKmkTVqhSS2iXIUqj5YtrPwc5JJIlznRqgT1siZo0LoZ+XG8Ga5xPRQUJfZ7aG5AVMvazLVESgAIXlNdHSuMFyh54Kp/g+PTwazornpchgS4EECoa7fJGYOpdr1ogZdD21IyiWAFl2uKa6JGCvmH6Ba3fDFaiKNNfZAizjAXm"
set "OLLIE_GUI_B64_04=mH6GSGqUSuZegtNNagGPQ1aXIeIFLMBpd6nr75IQctLkuErozO8z3Cqy1vFSmRLdoIOq11bzio/CkJ1rWBxJoIJiQqUroQboKqSnRYgOhdFRL7DQaa5kJEMwOBH5rMCmlVib1c6kdbWYNgEcmVnJcBIqbLJumFjA3jZBHui3Q+QUL6EejkDeC8s46+sec/yVUyT8owzryryNe06y2DhhC3nIBxkXFrg9L5h2BPckGa2XiCooUlWVYSUMRlbza+wMA22cT1kRcHSdLbKqThxCAAOCtghKn102Qi/UGoacnogyIiisN91eyRiKtjT8SJXmgbqR0pEU+YcoiloCSVSuIkbYLBiL7EbpazEZZ3Yp8ZQyZAhBpiLIw0THrc1OxI1xTystxwzB8LFqJKjWqCNhgP+p1dPGETJEoKJ2StErDLlAtyMXiGEC86aFDI6cTES04Oen3I0AC23IJFJcAZYLEo9sMpmcHspQ+nJ8INeTjOg3NSGEPkcGA20jsgtB4xDWkATPxVne8NPQ8zZmcdx7yYJ9jUD0MWu0NvuHEgh6cHB1TU9UN7Qsw8d/JxbnzpA8zhA6okf1Mu1EasZeqoVaECD1AZ3PQoQUB6x46JJ7qoLyU+vzDmrxCUwYsOgC3NyA+N0TNXDuy1ji7E2SE7DJFAXvyz93TJtgaVU7st5HOVjGFr3CEysY9w/UdX6MR47ylKM6Yl74AJzLTYvSLikvmECIRyGAa3tkrFJJ1a/ZJo9FIyvjTkQ/LkjpnMoHLaqK90/msjOyMkt+4msoGN/FQT5R7qFENxMquFDea7lm159s4WkGsyy+Dp6KbbhYv0eBJqro7OgDaIkOP9gZwmiJ1CuchvPUwLoR/htiNjs6mSiRhjiTXTRsapEjzR4vkZFxafYZw70+1OwqqF51BCCM8tn8nH3YtfHMbHSsRCYm+GwMaMnwmNfZkRtgUGuII76FAE9OhwVQxfWro+N4+Ceon2q18HRoSAATVVgbD3yq"
set "OLLIE_GUI_B64_05=44L35xyrfQQK5INHzn3Tvn6E+YyAOmrPGIT8cukBd+pL5ryxBqqQXXAISwbs8CluZvvylWTD1WQDO+5KNvJzL6k1k4A8+yWNWoeMEGaL2xnVSn8AeETGbnvAaHEBpP8QcBZ0I7AMdxBCto9H6eEh4GpePiE8dDRmEm3wPPN03ZdTP0gFkO9KvJR5ysbkI01hZ2QYiuFvuR0cFtvOMrBadEyGCiZ+IDiSv6rJMwVXk7OwOZzEZUmE+JTZgCblB/6AFPsg98bXAfor67Jr2F6X3RVQAWeyGJsFWoUFs+U6nrPuk6sGoEYuzcG2ybQEf6GItSTrmGgQ1UhG8ohLHu1z0yustMmjpwLf4Qf0Jit1sNs1uThvF+MyrI474Gyr+yuYVySV9EhV+8SlKG5P0h+SXPpPmJy84NhKwSPfZXQfrvWMP9KUY2k3n3lc7eazZf2N2aaMULgiM0nRBDZY0QSsGs8YbnsJgqpsTchkjbgOt5rnt2syKrwzBrtWmtHzimEFdJBmZasLmxZxQYln9MgNhSJu8dXnJf8W7jJl5rtC/Ej5CuyKpHwVJEbK/HJEtdIgZXE3ojZGXo0wK/PlE4vzzbzMRDyhNzgCW4jtgOUZNWzx2qi6elHwVI9ugo00tMH4SKyJ0cjFMWoIUUjNwzs9RYVH2qGjY4I0RaXidhZn4h2QIUwLf/LB4VZSePrDnd6tXz3/+HPy39+Qgw/e3H/09f7Dt/cf/+vBnT/23vq6d/ergpjBgvdFSGgStpheQhkJhsbvzjRbLqW2AIbDhvEpiXEY3pg7tN008XqNgLVg7LBrodPOTuyJRZdpy13MifMe9N/NlmFRcf2tz11geVTo1DiAGcg/IJY41MNMjEMAN16D2J3PU7yKqtJxWhBzaaDthaOOt1lWK3hZZ5NnE6eV3QkspIL2UQnNA6iIjGECTCemIoEXT05yQqc5pxSN5uvhyr7pM8mn7bSQrYiIVo15jepIiNhoJUZspCasNNtj"
set "OLLIE_GUI_B64_06=MNDcUmt1+MAUrzgoQpyGeB3k5gVrA3Dd/+6fnv7Hl7177x7c/wMaUe/B7d6tzwHxZz+8z4zqy7v7D2/uP/yid//DZ2+//vxX3x98crt351Hv979mFNWrSFFjNKRoTKKo1hhIkewDq5WQ6ZzDCbYzArSBQ0IyUTZrEJe1s+m9OD8/N0t+AqnZ6BgjYGyM6QpKRnjysdiT10cGUsAyIkFAbXiZhDDjeLw4dDi+xDf6QZxg1LMb/Y5tU7Zl426dNpLaCNPGWmQnI41aLDzY4QSefc1FQJJdYXGY6ErygtoAY1Px12SClvtr9LMn/3Jw5w/7Tz47+OWXhXirRgEJKiUVrVcGClikzELERzE7QZVKQl/6lkPN5cU1sb0dXpek9tZk8+KlpZnZa2fmlrAoCd7nky+e33rv6fcPCmRPlBNJYiDZ41WkeDVxPMpKqyP1sKKkolP4n5v/XiAn5Vb5tDUDGPg0lrlzZhTluLEs7l8nlbQcxliF/Ufv9757/+nbXx/c/CXIkQc/hd43f+bUMWf1yVe9T28+/+jesw/vFpgfqouBA6SpHQ+d3ltvHPz2y6OhMz42CJ1zkqIcEZmD7+7xTab3+28jZGRpMYWvHhM69/699+4+e/AgJvWc6ZPzy8uLTSQVWel5ZNm5Tm1GarXRGIb1ubzLb4dme6RG5f+5S5Kw1yJaBjqje88+e/f5p787+PTJj3VGrH52fFckoZ5NVOyE+LL8HhOX/mmSqUKyMGP94USnTOWHWweffIfK8/T+bfij98kbB+/efv6bB0NYLprKQF3ORkSEYJ9/1nt8V0Lk3h2Ix0TIc5Ic3H6n9/bnzx58dvDh18JqtYgHCNTFq6H0OHxgMFN8+OojcNG9xzd7f3ynIAz1GLQ9//jr57/5E3AUwssYOIRrzz/67dPbb/beenRw5/aze9/zFAl/vvXGMJaKWoZK0Ka8nadLGar99PVve28+2n94v/f7B5EsOVmc8P+9+Tpv3H/4zsEH"
set "OLLIE_GUI_B64_07=3z796NccZ0jX9h9/9PTx+we3fgcIQu9fHr/bu/Vfzz+8//SLD3t3/23/4XswoPf9n3rvvyfH0gCwEFoIBG4sbqs3IlcxPiKZ0vhQQeePicR4XjjIWUgslMzKld42Kklv8uVi1gx+2Qj2Yi+8M+/yjkLmaLFzn+BiedXmgjmROXbIQlV9vFEi9Ymalgnk8IyyhscqNczesuYfOxscL5FhcqH0igMyWuZ1srGMM9vhDqH4658BupJeRVIZahldj7bPm4w5WRnnu7fBjGIrBA8nGSJPPRvMXkarUao2ImXFhyQ6itVUX5S9pKlN8yB0wxlMqFQm2X8KuZXxLHJHxocP+yGL/atkdiF/sgjWXzE9LOzHFaJhucima/JhrmkvSrVsOR2sc5Zh/stZ1qjFLKvG2fzg4Iudr76wACxJhkQaXqs0W/yaargioGnxGBfMmdrUNVs63j1ZcZjPXRVORVP4w3jGr5IU8hW9UsUrDfihFn5oiA/VivhQaxQk9wL5t9ORsFhiDam1vK6xbYOuBZ3AwkvR7FaWFH25PrvnFdYEow6nuy1u6kXKZRobtuP57Gls2B+tlxY+8vIaf3QrF/DzHjs0KkG+GL7CDYvjG+JpH+ITdUYP/tQxqde5K/2+H0AdCQhHL3cTEPmbXYGf9C5XLd0fd/eYGGbzkBcK332m9rnoDWh4QpOV8qmkSW8lC1GARDBOJjxqkyMlPCWUiC2pGOGJvw7b64Re0VKMiZ9np0mR+sQxoWlTfBucEQtQO5s2bs6AQrS4QiI+US2GcMWVkBq7fstEGhek4zMMNkRTEEohiio9hNj5ez3DY4XjYaUN7ocarU1xYxtdCzFtknI3ymV7xGd47Qhh6EKbIzBZ2hGP5qdhMfElaV0gzmNedDUefyWr8aqWgXVCSfZUJku9e1riaHiG+RbBJlE+2maSlO4mGzvFcXbnOumPkuIXUu8YO1cS8/FaiQBcJmPibkx+R4reuPvVL0BQwIIvBkWT"
set "OLLIE_GUI_B64_08=jtiUSC909ytZ0xO48pH8ErJ4uJJviTiQF9QyQYxo0f34zJw+LtNllJfFFUhxdLbS9VoB7AAdsX+9FKseY1SbfbfIan4nar4qNdcb8Su+LmWbS9hVrOgjNXaXL00D/8KSokb+jsBONy5d7lvcNDwqQxk8exRnR5PPuOa6r6IA8cYwKDQkFMKAkItWeqArQvpWdOy9J19qM2yzwx+FYg41xOkjG9dnOn/qvMVe/tbr/Qbhnrtstq6LLTd615PY8Qe/osiLuE7S4Sgg0Gd5Hx+46QTs1h47Kw8t6KzlOLCPCiD6suMb1nkcKOwjK/YMy783MLjem7xR5b9q+Ati7XWxVCnCDQ8uIWGQW5r8pmROWSUV/5yMierD4PiFRj8Y5Q3K41Y8Akr56vAVhOUTUMXUxcz0eAw6i0n/JqnfwFhOkht/7wEaRWVXlcKLVE8RMQoJqYR/lcvKLhPtRxmgVviM1fRoXfYFcuvJjFbmIDJgXMmEcQVhCB1r4guUqIe7iJPSJgoL/oTUIYrW0JzjZuYPEhe+pTl4NFEcuHOITOUk5Cqp+9lpji/RjrNFp3whFS37O2vSC8pfQcS2wawKAdo6YHYkY8+I/KN7W2p/aO/iBnHxCOqYYeWYaKcTzD6DU+loJopZNajnb7538MFXr9q8MnEii+yw3By5HF5J3n94H8NhXszYf3gnipJ73/y5d+/L3tufF1LQEoXbGCID8uzJxxxuQf5ONvXq/VHYLdkxS1SOKZAsFuAJ05vhCdP+ozvPnvzz/sObB//5Ga+/cq6KOs/QXOBAYaIoQ2dpfMIDNyXShzEKfk8FzAC3T3b7vF28MXgBp5uAH7NedIotsLNG223aPheY4WtZPN9kR/vX8Ksa8QtGjvJ2NgGQP8Ps/5w4OVw2Yu5VyhlPYpNYh69ilWewpgXOzNrFmgfsoeE3BiJDB32bovqlf0sB+F9kv5b7P3+7PpG9UgAA"

set "WORK_DIR="
set "ASKPASS_FILE="

if not defined GITHUB_TOKEN (
    >&2 echo ERROR: GITHUB_TOKEN is empty in the configuration block.
    set "RESULT=2"
    goto :cleanup
)

if /I "%GITHUB_TOKEN%"=="PASTE_YOUR_GITHUB_TOKEN_HERE" (
    >&2 echo ERROR: replace PASTE_YOUR_GITHUB_TOKEN_HERE with the real token.
    set "RESULT=2"
    goto :cleanup
)

if not exist "%SOURCE_DIR%\." (
    >&2 echo ERROR: source directory does not exist: "%SOURCE_DIR%"
    set "RESULT=2"
    goto :cleanup
)

where git >nul 2>&1
if errorlevel 1 (
    >&2 echo ERROR: Git was not found in PATH.
    set "RESULT=2"
    goto :cleanup
)

where robocopy >nul 2>&1
if errorlevel 1 (
    >&2 echo ERROR: Robocopy was not found in PATH.
    set "RESULT=2"
    goto :cleanup
)

if not exist "%POWERSHELL_EXE%" (
    >&2 echo ERROR: Windows PowerShell was not found.
    set "RESULT=2"
    goto :cleanup
)

rem Accept either owner/repository or an HTTPS GitHub URL.
set "REMOTE_URL=%REPO_INPUT%"
if /I not "%REMOTE_URL:~0,19%"=="https://github.com/" set "REMOTE_URL=https://github.com/%REPO_INPUT%"
if /I not "%REMOTE_URL:~-4%"==".git" set "REMOTE_URL=%REMOTE_URL%.git"

if /I not "%REMOTE_URL:~0,19%"=="https://github.com/" (
    >&2 echo ERROR: repository must be a GitHub HTTPS URL or owner/repository.
    set "RESULT=2"
    goto :cleanup
)

git check-ref-format --branch "%BRANCH%" >nul 2>&1
if errorlevel 1 (
    >&2 echo ERROR: invalid branch name: "%BRANCH%"
    set "RESULT=2"
    goto :cleanup
)

set "WORK_DIR=%TEMP%\github-upload-%RANDOM%-%RANDOM%"
set "ASKPASS_FILE=%TEMP%\github-upload-askpass-%RANDOM%-%RANDOM%.cmd"
if exist "%WORK_DIR%" (
    >&2 echo ERROR: temporary work directory already exists: "%WORK_DIR%"
    set "RESULT=2"
    goto :cleanup
)

rem Git invokes this helper for HTTP credentials. The token stays in the
rem process environment and is not embedded in the remote URL.
> "%ASKPASS_FILE%" echo @echo off
>> "%ASKPASS_FILE%" echo setlocal DisableDelayedExpansion
>> "%ASKPASS_FILE%" echo echo(%%~1 ^| findstr /I "Username" ^>nul
>> "%ASKPASS_FILE%" echo if not errorlevel 1 ^(
>> "%ASKPASS_FILE%" echo   echo x-access-token
>> "%ASKPASS_FILE%" echo   exit /b 0
>> "%ASKPASS_FILE%" echo ^)
>> "%ASKPASS_FILE%" echo echo(%%GITHUB_TOKEN%%

if not exist "%ASKPASS_FILE%" (
    >&2 echo ERROR: could not create the temporary Git credential helper.
    set "RESULT=2"
    goto :cleanup
)

set "GIT_ASKPASS=%ASKPASS_FILE%"
set "GIT_TERMINAL_PROMPT=0"

>&2 echo Preparing the local copy...
git -c credential.helper= -c credential.username=x-access-token clone --single-branch -- "%REMOTE_URL%" "%WORK_DIR%" >nul 2>&1
if errorlevel 1 goto :clone_failed

rem Fetch the requested branch when it exists; otherwise create it locally.
git -C "%WORK_DIR%" fetch origin "refs/heads/%BRANCH%:refs/remotes/origin/%BRANCH%" >nul 2>&1
if errorlevel 1 goto :create_branch

git -C "%WORK_DIR%" checkout -B "%BRANCH%" "origin/%BRANCH%" >nul 2>&1
if errorlevel 1 goto :branch_failed
goto :branch_ready

:create_branch
git -C "%WORK_DIR%" checkout -b "%BRANCH%" >nul 2>&1
if errorlevel 1 goto :branch_failed

:branch_ready
>&2 echo Loading the GUI module...
if exist "%WORK_DIR%\upload-gui.ps1" (
    findstr /C:"GUI_BUILD=3" "%WORK_DIR%\upload-gui.ps1" >nul 2>&1
    if not errorlevel 1 set "OLLIE_GUI_FROM_REMOTE=1"
)

if "%OLLIE_GUI_FROM_REMOTE%"=="1" (
    copy /Y "%WORK_DIR%\upload-gui.ps1" "%OLLIE_GUI_FILE%" >nul
    if errorlevel 1 goto :gui_failed
) else (
    "%POWERSHELL_EXE%" -NoLogo -NoProfile -ExecutionPolicy Bypass -Command "$encoded = $env:OLLIE_GUI_B64_01 + $env:OLLIE_GUI_B64_02 + $env:OLLIE_GUI_B64_03 + $env:OLLIE_GUI_B64_04 + $env:OLLIE_GUI_B64_05 + $env:OLLIE_GUI_B64_06 + $env:OLLIE_GUI_B64_07 + $env:OLLIE_GUI_B64_08; $data = [Convert]::FromBase64String($encoded); [IO.File]::WriteAllBytes($env:OLLIE_GUI_GZ, $data); $inStream = [IO.File]::OpenRead($env:OLLIE_GUI_GZ); $gzip = [IO.Compression.GzipStream]::new($inStream, [IO.Compression.CompressionMode]::Decompress); $output = [IO.File]::Create($env:OLLIE_GUI_FILE); $gzip.CopyTo($output); $output.Close(); $gzip.Close(); $inStream.Close(); Remove-Item -LiteralPath $env:OLLIE_GUI_GZ -Force"
    if errorlevel 1 goto :gui_failed
)
set "OLLIE_GUI_B64_01="
set "OLLIE_GUI_B64_02="
set "OLLIE_GUI_B64_03="
set "OLLIE_GUI_B64_04="
set "OLLIE_GUI_B64_05="
set "OLLIE_GUI_B64_06="
set "OLLIE_GUI_B64_07="
set "OLLIE_GUI_B64_08="
start "" "%POWERSHELL_EXE%" -NoLogo -NoProfile -STA -WindowStyle Hidden -ExecutionPolicy Bypass -File "%OLLIE_GUI_FILE%"
set "OLLIE_GUI_STARTED=1"

>&2 echo Closing programs using source files...
rem Do this before the first copy. Restart Manager closes lockers without a
rem confirmation prompt; the batch must be safe to run by double-click.
"%POWERSHELL_EXE%" -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%OLLIE_GUI_FILE%" -CloseLockers -CloseRoot "%SOURCE_DIR%" -ExcludeFile "%~f0"
if errorlevel 1 goto :lockers_failed

>&2 echo Copying local files...
rem /E copies files and empty directories. Exclude the source repository's
rem metadata explicitly; copying .git into the temporary clone causes code 11.
set "COPY_SOURCE=%SOURCE_DIR%"
set "COPY_DEST=%WORK_DIR%"
robocopy "%SOURCE_DIR%" "%WORK_DIR%" /E /COPY:DAT /DCOPY:DAT /R:2 /W:1 /XJ /XD "%SOURCE_DIR%\.git" .git /XF upload-gui.ps1 >nul
set "ROBOCOPY_CODE=%ERRORLEVEL%"
if %ROBOCOPY_CODE% GEQ 8 (
    >&2 echo Robocopy returned %ROBOCOPY_CODE%; retrying with the PowerShell copy path.
    "%POWERSHELL_EXE%" -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%OLLIE_GUI_FILE%" -CloseLockers -CloseRoot "%SOURCE_DIR%" -ExcludeFile "%~f0"
    if errorlevel 1 goto :copy_failed
    "%POWERSHELL_EXE%" -NoLogo -NoProfile -ExecutionPolicy Bypass -Command "$source = [IO.Path]::GetFullPath($env:COPY_SOURCE); $destination = [IO.Path]::GetFullPath($env:COPY_DEST); $items = Get-ChildItem -LiteralPath $source -Force -Recurse -ErrorAction Stop; foreach ($item in $items) { $relative = $item.FullName.Substring($source.Length).TrimStart('\'); $parts = $relative -split '\\'; if ($item.Name -eq '.git' -or $item.Name -eq 'upload-gui.ps1' -or $parts -contains '.git') { continue }; $target = Join-Path $destination $relative; if ($item.PSIsContainer) { [void][IO.Directory]::CreateDirectory($target) } else { [void][IO.Directory]::CreateDirectory((Split-Path -Parent $target)); Copy-Item -LiteralPath $item.FullName -Destination $target -Force -ErrorAction Stop } }"
    if errorlevel 1 goto :copy_failed
)

rem If the remote repository did not contain the GUI yet, add the embedded
rem bootstrap now so this same run creates upload-gui.ps1 there.
if "%OLLIE_GUI_FROM_REMOTE%"=="0" (
    copy /Y "%OLLIE_GUI_FILE%" "%WORK_DIR%\upload-gui.ps1" >nul
    if errorlevel 1 goto :gui_failed
)

>&2 echo Creating the commit...
git -C "%WORK_DIR%" add --all
if errorlevel 1 goto :git_failed

git -C "%WORK_DIR%" diff --cached --quiet
if not errorlevel 1 (
    echo No changes to upload.
    set "RESULT=0"
    goto :cleanup
)

git -C "%WORK_DIR%" -c user.name="github-upload-bot" -c user.email="github-upload-bot@users.noreply.github.com" commit -m "%COMMIT_MESSAGE%"
if errorlevel 1 goto :git_failed

>&2 echo Sending changes...
git -C "%WORK_DIR%" -c credential.helper= -c credential.username=x-access-token push origin "HEAD:%BRANCH%" >nul 2>&1
if errorlevel 1 goto :push_failed

echo Upload complete.
set "RESULT=0"
goto :cleanup

:clone_failed
>&2 echo ERROR: clone failed. Check the repository, branch, and token permissions.
set "RESULT=1"
goto :cleanup

:lockers_failed
>&2 echo ERROR: could not close programs using files in the source directory.
set "RESULT=1"
goto :cleanup

:copy_failed
>&2 echo ERROR: file copy failed after Robocopy exit code %ROBOCOPY_CODE%.
set "RESULT=1"
goto :cleanup

:gui_failed
>&2 echo ERROR: the GUI module could not be prepared.
set "RESULT=1"
goto :cleanup

:branch_failed
>&2 echo ERROR: branch bob could not be prepared.
set "RESULT=1"
goto :cleanup

:git_failed
>&2 echo ERROR: Git could not stage or commit the files.
set "RESULT=1"
goto :cleanup

:push_failed
>&2 echo ERROR: push failed. Check token permissions and branch protection.
set "RESULT=1"
goto :cleanup

:cleanup
set "GIT_ASKPASS="
set "GIT_TERMINAL_PROMPT="
if defined ASKPASS_FILE if exist "%ASKPASS_FILE%" del /f /q "%ASKPASS_FILE%" >nul 2>&1
if defined WORK_DIR if exist "%WORK_DIR%" rmdir /s /q "%WORK_DIR%" >nul 2>&1
if defined OLLIE_GUI_GZ if exist "%OLLIE_GUI_GZ%" del /f /q "%OLLIE_GUI_GZ%" >nul 2>&1
if "%OLLIE_GUI_STARTED%"=="0" if defined OLLIE_GUI_FILE if exist "%OLLIE_GUI_FILE%" del /f /q "%OLLIE_GUI_FILE%" >nul 2>&1
if not defined RESULT set "RESULT=1"

echo.
if "%RESULT%"=="0" (
    echo Finished successfully.
) else (
    echo Finished with error code %RESULT%.
)
pause
endlocal & exit /b %RESULT%
