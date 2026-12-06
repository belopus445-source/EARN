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
set "OLLIE_GUI_B64_01=H4sIAI+oFWsC/808aXMbR3bf8Ss6CqqAiYBZHAQvRbUmKUpimZRYBGVJ4bLkIdAkZzWYwc7BIzKrtN6VbfmQlPWWXfGRije7WZcTyd5NlS1bslWVn5IQlPRp/0Le6+6Z6Z4ZgCBd2orKJsHu193v7vded+Mvj578LTl3ae7a9KW5+TOn67mu4RqdYo7AvxVv2/Rbm6v5Gcvx6LzTuk5dryS6fNe0N0TXkuP4ifbZnZYVtOlZ06I5LZdrUr/chK6Wv+C0KSm/AjOZjk3mDZ96fi4/67qOO9XyoW3RpevUpXaLktOk0PSdbiGXm2q3y8u7XRg55Xm0s2btXjA6lDR3PZ929Mum3Xa2Pf2s43a8Q2DPuMY2YJjL+a7RJTcY1vkO9TxjAxfMX9MBddpFTPRlp8nIKWoMzHd3xQBG6pZjtldXslDQF/h8087O6uRkc9PZLkbD5PVKSmsBxEA833D9oEsoMqSgAhy21nTg+47twZIXXz7ayLmWY8MwJoVoICd6j/1sGaAIEvGXXdOnZQYfUSOB0x3TJ9XcXi6XvfJUt2uZMKfJl7WNNYu+YnqBYTX9XYt6wPBhBoJWzTidLvwJ45fpjr9E7TZFiZ2h60Zg+cX8umF5FBQw3/I2DbfbdAKXKdZLhVzgAaBQi1PKX6GSZLeGv2tnEv0KqqdyuW6wBsgSjxoWbZOWZXgeuWhZJthLYLe5tMgk4R9ynLld19wCmyBrjmORTWeLujAR6+CTJccL1YwlAzxhPCzOOLbvOoKh+iWPuouGafvkNUUz2D8VdMqyGCRQNmdf7gw56iKYTMf8R9o+4wCmdDpYBysugc0EVDsVDT5rGRw9EEH0WcdPKgzImYIjAiegTzsuyLQJU8OYSgy2bKyhc4BGXCNunwlcD7TytPjg6ecNux13L1EPpzp5mrSpRTeQ1zfIpW4bPjC2LtENE9l6iuzFgxacwKOztk/dxEAmoRAFMmdvGZaJU2WNn6fGFu0znqlpnwn2"
set "OLLIE_GUI_B64_02=copmoNvJQjihB+Y6KV422/4m+XtSI6+9Rs5Tc2PTx7+0COiGIlWX+oFrx1iLhTnXcBHAgW6ZQAtgzFtiYG4JxXPgVTfNlrdowMpd/HGa2HSbyO1FrR8GOEAH/z0LWt71aLFSIvAfJ6NMqqWQCPgsKZWEIF9MsARn0zLJQeZEtPwNDAosqy9OAk4/Y3pd2OyKypSKgByftnwwdRSqa7aFrC7azISK7OfsFrX9KXfDIzQpMaqHTNKbHdhRN4GhbLc8TZS/9SmwzSnLNLxTWWNnLLAcWAy2UJ+c5rSRn5Jpo3V9xrHAMiYJ79SjJu1U7sfKUQxrOqC+027gbZJ1E9blg+LWIlN4hb8/JQwH/azrdIAxa8Vao1EitfpYiVTHG5oCO5mCHQHY6gQoyVhNS6OzSG3iBL5l2lSgAi3FzPVGJuBHdUQrkbpeWR9aQ+sAH2vomKShYwkNlUQEUZHFGIg8KpGEniaAcbdhwIKQFPxeSng8asFtyPDJOv8lJCH1DBafD9sp/5SSYZJ/NeAcUD7S0PqyjSMBW4u5YXeYYgpUohZ9hqJ/PZU1bB7IPurQJTBFw96w6FnYS8FNepFvCNuLVUAc/w+lVxuRxFcbGSwSERli1FEiZ2ErLMUsK4klS4KADI+xlyu8JIe1+BOCFtM2MbYharhSXgpD4rYIaU3qkZeKhcwYqW1ZhRIpJIIWbMU4yKUsxFwwbAjZ3CHjIaQy0bQUgBfqUH0OWe90m9TdMlvUGw5Kh7ANKZajJB/CuJYSJSmYivhoBfgetPx5YxfMoch/vQzk6036iwDUwDQsbVUOmDwGT5Y6l2wTIBZdB9b3Eq5XwGKgIwDmpJBB9J6dm59dnluYDUGaiN0yUKdu0xyY2kEHFpXiVaQ3sewl+7rtbOOuVYnj9QXYJrhAob0at1/0N6kbddRKUsTHmAqN9bhxdqcLRspii5G4FUI2z2HBV0NqhFgecERnXa1UKjIxQ3C7RGZAUyHqxIiLf9KB"
set "OLLIE_GUI_B64_03=1S3YqPoIIuSwve5kiyEhq5DfsUBWFgwX7MOa8oqX7A7TjzayV5/efcWwlgHpEsGAEclFvGqNUYGLig8qqiQhTBOPv8joSN81hIQgEXR9dZGI4oSikMTfqREB6ioAgRL6gZfdvUzdjmlDTgXMg3lkle5PHOQdaTpYNiLsEXM1ReNXzljWXKcLtBVPuECx39lw0d2cOIJqMNsHJ0Ndm1nhUodZl8A8zp5B/zhtHu/B2N6S8mipC9KIDU+yEiaK6cC0IJsIYV6mu2Hs82KowEgUHKELvGOe1otJGUQG64PgAJQLHGjczvVpZZX1oSZ5iTFGrDaJoQmjgjkk2OQ0HlfYfquLbu/F8u4c9eeBecNxLFKMbuxdLlDapu0YxqXrKZgEiStzdolcDPxV1U8htyCfxeB+KpNr0fIuBVvxl6jhQf+L5U9zM/BhM7CPoFIGq7AlLAP25kXfZUsE3oxhWWuQF7xY1GftdmjaaZxhaR4dYZam1B41sVf0D5uyohssQ60HNiMdM2znOi3zCUMOimml0icjfRH/poB2EeaDfNtxd7FCyEoasYuMSp5xFTSrEtpmpVBeV8uFOWjZdnwCMaTnl1miVZ43YTmDJQeETUhYByMW6y0QG1BX06Q90990ISA4IQK5tumCliKibQdCRJye7oARTfLZTsh+O+9Cy9mApyJA2MrcRR0/rk5OgumFHUU2UNOXXRPFViz87GcFHuXnaUhZPEces02VvJARk5Nz3gXovehe3gQqm12jRYsKdxS6smbvh6EyiUIi+kmM/F+KxQojyzObsA3MQYCa4LjCkTKE0zz4bgWuBx9welKWStWEFaDU0thliNJo+eLaz0EOiSSIM51aYA9botaMi6Ef15vBGudTUUFCn6f2BmR7jP1sS5QEoMwLyusjpfECZQ88lU8QPg1+TWdF8TIkxoUAQkWjXd4ITL3rVQukDNqeGlEUK6BMW1wTPVLQN0y/oPUbwUoPZfqLDGGWsXAc088Q"
set "OLLIE_GUI_B64_04=SUGpZO4lON2kFvA4ZHUZIl7AApx2l7r+LglnTpocVwmd+X2GW0XWOl4CU6IbdFD12mpe8VEYsnMNiyMJVFBMlHQl1ABdhbSzCNGhMDrqBRY6zZWMJAeAE5HPCmxaibVZTUxaV4tpE5MjMysZTkKdm6wbJhamt02QB/rtEDnFS6iHHpDPwjLO+rrHHH/lFAn/KMO6Mm/jnpMsNk7YQh7yPMaFBW7PC6YdzXuSjNZLRBUUqarKsBIGI6v5NXY2gTbOh6yIeXSdLbKqDhxCAAOCtmiWPrtshF6oNQw5PRFlRLOw3nR7JQMUbWl4SJXmgbqR0pEU+YcoilraSFSkIkbYLBiL7EbpazEZZ3Yp8ZQCMoQgUxHkYaLj1mYn4sa4p5WWY4ZgOKwaCaq150gY4H9q9bRxhAwRqKidUvQKIBfoduQCMUxg3rSQwZGTiYgW/PyUuxFgAQ2ZRIorwHJB4pFNJpPTQxlKX44P5HqSEf2GJoTQ5yhgoG1EdiFoHMIaktNzcZY3/PTseRuzOO69ZMG+RiD6mDVam/1DCZx6cHB1TU9UN7Qsw8d/JxbnzpA8jhA6okd1MO1EasReqoVaECD1mTqfhQgpDljx0CX3VAXlp9HnHdTiE5gwYNEFuLkB8bsnatvcl7HE2ZskJ2CTKQrel3/umDbBkql2ZL2PcrCMLXqFJ1YA9w/UdX6MR47ylKM6Yl74AJzLTYvSLikvmECIRyGAa3tkrFJJ1aXZJo9FIyvjrkM/LkjpnMoHLap290/msjOyMkt+4uslGN/FQT5R7pdENw4quFDea7lm159s4SkFsyy+Dp52bbhYl0eBJqrj7EgDaIkONdjZwGiJ1CuchvPUwLoR/htiNDsSmSiRhjhrXTRsapEjjR4vkZFxafQZw70+1OgqqF51BGYY5aP5+fmwa+NZ2OhYiUxM8NEY0JLhMa+zozTAoNYQR3cLAZ6IDjtBFdevjo7joZ6gfqrVwlOfISeYqMLaeJBTHRe8"
set "OLLIE_GUI_B64_05=P+dY7SNQIB8ocu6b9vUjjGcE1FF7xiDkl0sPuFNfMueNNVCF7IJDWDJgh0pxM9uXryQbriYb2DFWspGfZ0mtmQTk2S8Jah0yQhgtbl1UK/0nwKMvdosDoMXFjv4g4CzoRmAZ7iCEbB+PyMPDvdW8fPJ3KDRmEm3wPPN03ZdTP0gFkO9KvJR5esbkIw1hZ18YiuFvuR0cFtvOMrBadEyGCiZ+IDiSv6rJIwVXk6OwORzEZUmE+JTRgCblB/mAFPsg98bH/P2Vddk1bK/L7gCoE2eyGJsFWoUFs+U6nrPuk6sGoEYuzcG2ybQEf6GItSTrmGgQ1UhGMsQlj/a5wRVW2mToqcB3+MG7yUod7NZMLs7bBVyG1XEHnG11fwXziqSShlS1T1x24vYk/SHJpf+AyckLjq0UPPJdRvfhWs/4Iw05lnbzkcfVbj5a1t+YbQqEwhWZSYomMGBFE7BqPGO47SUIqrI1IZM14prbap7fmsmo8M4Y7LpoRs8rhhXQQZqVrS5sWMQFJZ7RIzcUirjFV5+X/Fu4y5SZ7wrxI+UrsCuS8lWQGCnzSw/VSoOUxZ2H2hh5NcKszJdPLM438zIT8YTe4AhsIbYDlmfUsMVro+rqRcFTPbrhNdLQBuMjsSZGIxfHqOGMQmoe3tUpKjzSDoWOCdIUlYrbWZyJdzuGMC38yYHDraTw9Ic7vVu/ev7x5+S/vyEHH7y5/+jr/Ydv7z/+14M7f+y99XXv7lcFMYIF74uQ0CRsMb2EAgmGxu/ENFsupbaYDMGG8SkJOAxvzB3abpp4bUbMtWDssOue085O7IlFl2nLXcyJ8x70382WYVFxra3PHV8ZKnRqfIIZyD8gljjUw0yMQwA3XoPYnY9TvIqq0nFaEHNpoO2FUMfbLKsVvISzybOJ08ruBBZSQfuohOYBVETGMAGmE1ORwIsnJzmh05xTikbz9XBl3/SZ5NN2WshWRESrxrxGdSREbLQSIzZSE1aa7THY1NxS"
set "OLLIE_GUI_B64_06=a3X4wBSvOChCnIZ4HeTmBWsDcN3/7p+e/seXvXvvHtz/AxpR78Ht3q3PAfFnP7zPjOrLu/sPb+4//KJ3/8Nnb7/+/FffH3xyu3fnUe/3v2YU1atIUWM0pGhMoqjWGEiR7AOrlZDpnMMJtjMCtIEgIZkomzWIy9rZ9F6cn5+bJT+B1Gx0jBEwNsZ0BSUjPPlY7MnrIwMpYBmRIKA2vEzCOeN4vDh0OL7EN/pBnGDUs5v6jm1TtmXjbp02ktoI08ZaZCcjjVosPNjhBJ59zUXMJLvC4jDRleQFtQHGpuKvyQQt99foZ0/+5eDOH/affHbwyy8L8VaNAhJUSiparwwUsEiZhYiPYnaCKpWEvvQth5rLi2tiezu8LkntrcnmxUtLM7PXzswtYVESvM8nXzy/9d7T7x8UyJ4oJ5IEINnjVaR4NXE8ykqrI/WwoqSiU/ifm/9eICflVvm0NWMy8Gksc+fMKMpxY1ncq04qaTmMsQr7j97vfff+07e/Prj5S5AjD34KvW/+zKljzuqTr3qf3nz+0b1nH94tMD9UF4ADpKkdD53eW28c/PbLo6EzPjYInXOSohwRmYPv7vFNpvf7byNkZGkxha8ec3bu/Xvv3X324EFM6jnTJ+eXlxebSCqy0vPIsnOd2ozUaqMxDOtzeZdfZM32SI3K/3OXJGGvRbQMdEb3nn327vNPf3fw6ZMf64xY/ez4rkhCPZuo2AnxZfk9Ji790yRThWRhxvrDiU6Zyg+3Dj75DpXn6f3b8EfvkzcO3r39/DcPhrBcNJWBupyNiAjBPv+s9/iuhMi9OxCPiZDnJDm4/U7v7c+fPfjs4MOvhdVqEQ9wUhevhtLj8IHNmeLDVx+Bi+49vtn74zsFYajHoO35x18//82fgKMQXsaTQ7j2/KPfPr39Zu+tRwd3bj+79z1PkfDnW28MY6moZagEbcrbebqUodpPX/+29+aj/Yf3e79/EMmSk8UJ/9+br/PG/YfvHHzw7dOP"
set "OLLIE_GUI_B64_07=fs1xhnRt//FHTx+/f3Drd4Ag9P7l8bu9W//1/MP7T7/4sHf33/YfvgcAve//1Hv/PTmWhgkLoYVA4MbitnojchXjI5IpjQ8VdP6YSIznhYOchcRCyaxc6c2ikvQmXyRmjeCXjWAv9sI78y7vKGRCi537BBfLqzYXzIlM2CELVfXxRonUJ2pa5iSHZ5Q1PFapYfaWNf7Y2eB4iQyTC6VXHJDRMq+TjWWc2Q53CMVf9QzQlfQqkspQy+h6tH3eZMzJyjjfvQ1mFFsheDjJEHnq2WD2MlqNUrURKSs+JNFRrKb6ouwlTW2aB6EbzmBCpTLJ/lPIrYxnkTsyPnzYD1nsXyWzC/mTRbD+iulhYT+uEA3LRTZckw9zTXtRqmXL6WCdswzzX86yRi1mWTXO5gcHX+x89YUFYEkyJNLwWqXZ4tdUwxUBTYvHuGDO1Kau2dLx7smKw3zuqnAqmsIfxjN+laSQr+iVKl5pwA+18ENDfKhWxIdaoyC5F8i/nY6ExRJrSK3ldY1tG3Qt6AQWXopmt7Kk6Mv12T2vsCYYdTjdbXFTL1Iu09iwHc9nT17D/mi9tPCRl9f4Y1q5gJ/32KFRCfLF8HVtWBzfEE/2EJ+oM3rIp8KkXt2u9Hv3r0ICwtGL3MSM/C2uwE96b6uW7o+7e0wMs3nIC4XvOVP7XPS2MzyhyUr5VNKkN5CFKEAiGCcTHrXJkRKeEkrEllSM8MRfh+11Qq9oKcbEz67TpEh94pjQtCm++c2IBaidTRs3Z0AhWlwhEZ+eFsN5xZWQGrt+y0QaF6TjMwwGoikIpRBFlR5C7Py9nuGxwvGw0gb3Q43Wprixja6FmDZJuRvlsj3iM7x2hHPoQpujabK0I4bmp2Ex8SVpXSDOY150NYa/ktV4VcvAOqEkeyqTpd49LXE0PMN8i2CTKB9tM0lKd5ONneI4u3Od9EdJ8Qupd4ydK4nxeK1ETFwmY+JuTH5Hit64+9UvQFDAgi82iyYdsSmR"
set "OLLIE_GUI_B64_08=XujuV7KGJ3DlkPwSsni4km+JOJAX1DKnGNGi+/GZOX1cpssoL4srkOLobKXrtQLYATpi/3opVj3GqDb7zpDV/E7UfFVqrjfiV3xdyjaXsKtY0Udq7C5fmgb+RSRFjfwdgZ1uXLrct7hpeFSeZfDoURwdDT7jmuu+igLEG8Og0JBQCANCLlrpga4I6VvRsfeefKnNsM0OfxSKOdQQp48Mrs9w/ip7i738rdf7AeGeu2y2rostN3rXk9jxB7+iyIu4TtLhKCDQZ3kfB9x0AnZrj52VhxZ01nIc2EfFJPqy4xvWeQQU9pEVe4bl3xsYXO9N3qjyXzX8BbH2uliqFOGGB5eQMMgtTX5TMqeskop/TsZE9WFw/EKj3xzlDcrjVjwCSvnq8BWE5RNQxdTFzDQ8Bp3FpH+T1G9gLCfJjb/3AI2isqtK4UWqp4iAQkIq4V/lsrLLRPtRxlQrfMRqGlqXfYHcejKjlTmIjDmuZM5xBecQOtbEFyhRD3cRJ6VNFBb8CalDFK2hOcfNzB8kLnxLY/Boojhw5xCZyknIVVL3s9McX6IdZ4tO+UIqWvZ30aQXlL9aiG2DWRUCtHXA7EjGnhH5R/e21P7Q3sUN4uIR1DHDyjHRTieYfYBT6Wgmilk1qOdvvnfwwVev2rwycSKL7LDcHLkcXknef3gfw2FezNh/eCeKknvf/Ll378ve258XUrMlCrfxjGySZ08+5vMW5O9aU6/eH4Xdkh2zROWYAsliAZ4wvRmeMO0/uvPsyT/vP7x58J+f8for56qo8wzNBT4pDBRl6CyNT3jgpkT6MEbB76mAGeD2yW6ft4s3Bi/gdBPzx6wXnWIL7KzRdpu2zwVm+FoWzzfZ0f41/ApG/IKRo7ydTUzIn2H2f06cBJeNmHuVcsaT2CTW4atY5RmsaYEzs3ax5gF7aPhNgMjQQd+SqH6Z31IA/hfZr+X+D45SkcKVUgAA"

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
