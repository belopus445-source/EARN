@echo off
setlocal EnableExtensions DisableDelayedExpansion

rem upload-to-github.bat
rem Double-click this file after filling in the CONFIGURATION block below.
rem The GUI is embedded; this BAT can be compiled as a single file.
rem It closes Telegram completely, copies the configured folder into a GitHub
rem repository, creates one commit, pushes it to the configured branch, and
rem pauses before closing.

rem ===================== CONFIGURATION =====================
rem Folder whose contents will be uploaded.
set "SOURCE_DIR=C:\PUT\SOURCE\FOLDER\HERE"

rem Optional folders below SOURCE_DIR that must not be copied.
rem Use a relative path from SOURCE_DIR; leave unused entries empty.
set "EXCLUDE_DIR_1="
set "EXCLUDE_DIR_2="
set "EXCLUDE_DIR_3="
set "EXCLUDE_DIR_4="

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
set "OLLIE_GUI_B64_01=H4sIAAAAAAACA807+28bx5m/86+YcwmQeyK3fOrlE2q9bAsn2YIoxzYMwVmRI3Hr5S67D0k+R4Cb1nHs+NW6iHGOczj30quRO9tpD3Cc2ImB/imtSEk/9V+4bx67O7s7pCgFLWok1HL2+2a+92Nm+Nc3736ETp2buzx1bm5+ZqKaamu21sqmEPy75Gzqbr25kp42LAcvYwOvw7uUkkrVsJuvubZedxesBkb597Dt6JaJ5jUXO24qPWvblj1Zd2Fs0cZr2MZmHaMJlKm5VjuTSk02Gvnlq23AnHQc3Fo1rp7RWhjVrjoubqnndbNhbTrqSctuOQfAztjapm6up1KurbXRNUp3uoUdR1snC6Yvq7NbddwmlKjLFqHZXM8qFMy1r3IEyuyGpTdWLslIUBfYfFPW1sr4eK1pbWYDNHG9XGQ0A1JFjqvZrtdGmAgkEwU4aK0pz3Ut04Elz/7r4TDn6pYJaFQLASJjept+1jXQq8D8eVt3cZ7CB9wI4HhLd1ExtZ1KyVeebLcNHebU2bKmtmrg93TH04yae9XADgh8EESwqmmr1YavgL+Mt9wlbDYw0dgMXtM8w82m1zTDwWCA6brT1Ox2zfJsalgnMinPAUBuFscj33wjkY/6f0szsfcRUo+nUm1vFYhFDtYM3EB1Q3McdNYwdLxkeWaDaQuNI/aQYsJt2/oG+ARatSwDNa0NbMNE9AWbLI7PTTPUDMiEyjA7bZmubXGBquccbC9quumiDyKWQf9FQScNg0ICZ3Pm+daAWGfBZVr6v+HGjAWU4ilvDbw4Bz7jYeV4gHzS0Bh5oILgWSVPURjQM4a4AkFAnbJs0GkNpgacQgi2rK2S4ACDZI1wfNqzHbDKCf7gqKc1sxG+XsIOmWpoAjVIfCKyvobO"
set "OLLIE_GUI_B64_02=tRvwQMW6hNd1ItbjaDtEWrA8B8+aLrZjiFRDPgloztzQDJ1MJcOfx9oG7oFPzbTHBNupiGWQsCMjOGYH+hrKntcbbhP9CyqhDz5Ap7G+3nTJNyUAuhbRqo1dzzZDqvnCTGpkEaABb+jAC1DMRkJg5gnZUxBVm3rdWdRg5Tb5mEAm3kTieFbpRQFBUCF+z4KVtx2cLeQQ/MfYyKNizmcCngWjEghki3GRkNkUKTtEOAEv/wRInmH0pInDqTO604a0lo1MGVGQ5eK6C65OlGrrDa6rsyZ1oSz9nN3ApjtprzsIxzWGVV9Iaq1lWW4TBEqz5QSKfFcnwTcnDV1zjstwpw3wHFgMUqiLJhhv6CdoSqtfmbYM8IxxxF6qwZByPPVD9cjRahaY75TtOU20psO6DCkczVKDj8j3J4jSoJ60rRYIZjVbqlZzqFQeyaHiaFWJwI4nYCsAWxwDIxkpKUlyFrGJLM81dBNzUmAkK12vMgYfxYqSQ2W1sDawhZYBPrTQEcFCR2IWKqjopE5CLAiQyCiHYnYaAybZhgJzRhLw2wnlsaqFpCHNRWvsD9eE8Ka/+lxIp+wpocO4/EogOeC8UlV6io0RAalFXzdb1DA5KcGIOo1JfD0uQ5sHtg+LugSuqJnrBj4JuRTCpBPEBn88WwTCyf++9koVQX2lSn+V8MqQVB05dBJSYS4UWY4vmeMMSCLGdipzQixryScULbqpk9oGRcuV/JJfEjd4SatjB53IZqQ1UsMwMjmUiRUtZBTqoDXPpFU2OgUVuV+hL9pWHWo4rrMTYbFKgPyXeaFGRzXdAJkbV0kNoJsejtUH55tAbv7s6k9B2JDloKjms9BKPK+bhHh/dUKs/zyDnSuk4le4oBRSQwY0k3wfEE0qPwO72PCL"
set "OLLIE_GUI_B64_03=cpA1yqY1F7huu7RWQMG3vOGicvh9aEgRDDTdZsRhYiMnshLJKJHMEcKr06BnmB3/DBWUmMlTyGB9GURYSJ+2HDcUAtIdZFousj3TJKrLRLC2JTlbFgtAHFiDoj0gF4HYQ9LjxESbm6CaJBIPLGCuEUygwnMe7I1YZ8QwAKEPufE+wv/3I7TcxMgntKVdRU1SLJE+AvLpKnY3MYRybHotbNPqH0FRF6FO7TEnuJRmoHoT16/APIa1CeVXHXKzgzab2AU7RdCqgKQMsCMbtyBHw4JQhG1gtQcf4VONNGv5moFxG+UXIJbrDoZOCmJNpVAQS4M0m5nE2L4WRm0mgPWta92N2k5ap9FMgEQfQAiyZ0HdEacDHW0rKP9TCzRPvCyYwW3aIIhjgcHVLc9oUJtbxdCoQJUD/UrgXyoETX+hxbkZZ5xScExkUGrGm5ojmSxDXJoyGtkl8Bns4eNhW1kg+Gmnbuttd7xOUhF1W4ZNSpp1mwRfGLsUC4E0b0HbGGQumgCGIYMXmPhPYw1aDSqhAbBp3oOqocoL6kXNxAY6FPYoZM1RAXtGs68MhF2EiqcI6ao0zLBZkzTo2qTgGYaMPTbGsEkSQ4NTXqb1ElAAlRObYMEjbjroBEWyfnF4lFRunPvJep2k9gEnGINOoESydXGUy/6UZTQOwYFYNTLp6+aVQ+BTBsrEekYq0RR1Bm/mz+nzGoQabtDC/hjbI6OFw0qaVg7hMPQGK+kL8YGL8QFaq8QHWdEijEoZSNM/AtSaYWmAzVtrMKmeE5D6hrbqAM27994g4+PQf3mGZvcjCAo26IP8Cm4lLZZ3B0KPjy/ojYYBHfWay8sEFmYNKvcJqgUeCKUlEtWPgKJSD5hAVCni+LzFNpskVC1aOiUFisosKA6l"
set "OLLIE_GUI_B64_04=LyoiJpdqHIsM+0hMl4irL4INZGLWrQFR9EF8G/ZyvY112dZMp00bvejEUhGTYU5WZkGv25ZjrbnoogakoXNzkDuolZA/RMVKXHRUNYTUQEcixDkH99imIyhk60SEnvRci3VXOgnsbAcvFdY6HE7idSwAy73u7+BegVaSkFHr4ztazJ+EL4JeeiOMj5+xTByx+jbl+2Crp/IRUI5k3QzzqNbNsEX7DcUWgYhIRRRSxBIocMQSSEc1rdmNJahv5JYgFQ3fy1xJs62RXDJcT2v0TEDy5j3N8HA/y5KbC0ULpBCpZ9QgDPkqrrPV54X45meZPI1dPn0ofwGyIspfBI2hPOtsi4UqyvPGtjSC3g8oy7PlY4uzZJ6nKh5Tq4yADUJtn+UpN3Tx0nB09SyXqRps41WqSn96BNGEZKTCQxd/Rq41h2zIZCMyUg6EDhlSIiYVjtM6kzTwA7gW+WTAfirJ7H5/r3PjF/ufPUN/+hp1P7258+bVzuvbO2//s3vv952PX3Xuf5XhGLSNWLQcPeaLySUikOBobOOjVrehO+KTEbBBYkoMjpQ3+hZu1HSyN8LnWtC26J7+lLUVRmL+CtoB4RUN4uwNid+1umZgvnfZ4yBHhPKDGptg2tCBrYMjzNgoFHCjJajdGV4kqkRNOmwLQin19T0f6mjJslggJ05N1k1MRLITeEiB+EfBdw/gInCGMXCdkIsYXaw5SXGbZpKKWDRbj6zs6i7VfNJPM3JDJGSVaNQoVnzChgshYZUS91J5xKBTM08tleGBGl62X4U4BfU66M3xVvvQuvPtr3b/52XnwZ3u898RJ+q8uNW58QwI3/v+IXWql/d3Xl/fef1l5/mjvdsf7v/iu+6TW517bzpf/JJyVC4SjqrDPkcjAkelal+O"
set "OLLIE_GUI_B64_05=xBhYLPhCZxKOiZ0yoPQF8dkkulm1NdqcSvg9Oz8/N4t+DK3Z8AhlYGSE2grRDI/kI2EkL1f6ckA7Is5AaXCd+HOG9Xh24HJ8iSX6fpKg3NPjWMs0MU3ZJFsnnaRUodZYCvykUi2FyoMMx+ns6S58JjEUZgeproQoqPRxtij9isjQcm+L3nv3H917v9t597T785eZMFUTBXEuBRMtF/oqmLfMXMWHcTvOVZSFnvwt+5br0M1ont7IBo5fAY2PzzlnPMM4a59v6i6utbU6zqaxuTFeO3tuaXr28szckqKgaxB9nny5f+Pu7ncvMmgbYcgmZJ8qCoi22eZQuJo6j811UjmsQyAq+/tEUXIyf77+3xk0JI6qNW+VESidDGIa7dyZMLJi3Zjnh2dxI837NVZm583DzrcPd2+/6l7/OeiRFT+Zztd/ZNzRYPXkq87n1/cfP9h7dD9D41CZA/bRpnI0cjoff9T9zcvDkTM60o+cU4KhHJKY7rcPWJLpfPFNQIyoLWrwxSPOzqJ/5+79vRcvQlZP6S46vby8WCOsElE6Dlq2rmCTslqsVgcRfSpte6art7A8IlUL/+AhSaBeCXjpG4we7D29s//5b7ufv/uhwYjunx09FAmky5kKgxBb1nE113OY9ieQ1IREZYb2w5hOuMr3N7pPviXGs/v8FnzpPPmoe+fW/q9fDOC5xFX62rKcEF6CPXvaeXtfIOTBPajHeMkzhLq3Puncfrb34mn30SvutUogAzIp2Ijm4qPIgc6ZkMNXjyFEd95e7/z+kwx31CPwtv/Zq/1f/wEkCuVlODmUa/uPf7N762bn4zfde7f2HnzHWiTy+fFHg3gqsTJiBA3Mxlm7JDHt3Q+/6dx8s/P6eeeLF4EuGVuM8b9c/5AN7rz+"
set "OLLIE_GUI_B64_06=pPvpN7uPf8lohnZt5+3j3bcPuzd+CwTC27++vdO58X/7j57vfvmoc/+/dl7fBYDOd3/oPLwr1tIwYcb3ECjcaN1WrgahYrQiuNLoQEXnD6nEWF/YL1gIIhTcyhYupkWa3vi1MxmGSg93IRfTO4zLxDrZi4wUmmfuY0wt75tMMceksANuVJVHqzlUHisp0kkO7ihL5FilRLo3Gf6Ru8HRHBqkF0qu2KejpVFHTmXY2Q52CMWubvSxleQqgslgQ2s7uHFap8KRdZx3boEbhV4IEU5wRNZ6Vqm/DBeDVq0idMUHNDoRryn+rfwlyW1SBn4YlgihUBin/0XYLYzK2K2MDl72Qxf7d+nsfPnIGFbf0x2ysR/uEA0qRYquiIe5urko7GWL7WCZiYz0v0xk1VIosmLYzfcvvuj56t+sAIuzIbDWhoio1w16w8RfEcg0WI0L7oxNbOt1dV533EsWjbkrPKgoEflQmbF7Kpl0QS0Uybk+eSj5D1X+UCzwh1I1I4QX6L+tlkDFEh1IrOW0tU0TbM1reYbm0mhSEKsvmzhduCcYvLDam/SKhxB8dG3dtByX3mv03wfrJZVPZHmZ3ZgUN/DTDj00ykG/6F+h9DfH1/m9LEJP8DK4rRWFSVytvNTrcncUEggOrl3GZmQXLjl9wqXK6Nb9UbPH2CDJQ1zIv7SXyHPBBT7/hEbW8kVZEy66ZYICCZE6GbGqTayUyCmhwGwuShE58VchvY6pBSUhmPBubZIV4R0/JtRNTC52SmoBbMp5Y+4MJASLR1gk9wuz/rz8SghkRl+l4YZ0eIZBQZQIQQlCiUkPoHYIIo5laA7dOB5U28LtLh5a6PWueLiJXBsi9AxuHf4cKrfmYBqZdYTQ7DQsZD4nrAvMOTSKroTwF2SD"
set "OLLIE_GUI_B64_07=FxUJ1TEj2Y4KWXi7rcSOhqdpbOFi4ttHm1STIIgFzSU8L2hbWXKgkIxHcfVzrbe0rQsxfHKthE+cRyP8bkx6S6jeWPhVz0BRQIsvOosiHLFFKj0/3F+SocdoZZDsypiy4suG1YFsQ006RUUJ7iZKe/pwm06yvcwvf/Gjs0ttp+5BBmjx/HUiND0qqAb9YchKeisYvigMl6vhtbo2psnFf5UtqJUSdMMyHtivTbIK+mcEmW5UuIC82NQcLM7SH3uYYAfIM7a+5kZJgHpjEBKqAgl+QchUG/5CxS/p68Gx97Z4qU0z9ZbGtl5bwQFSv9NHCtcDXZ0jpRsQAPOUy72ASM5d1utXeMolBpMn1wFjGV8MJ8LNU/+WI6/rBBsOCgJ1lr1jgE3Lo7f26Fm570EnDcuCPMonUZctVzNOE0DuH7La09/+vUaK6+3xa0X2p0T+QK29xpfKBbSRg0toGMSRGruzmYqskqh/hkKmegg4vMHZa478OmZ1KzkCSsRq/7qn4SIwxcQvDZPwpOjMxuObYH59azlBb+ziNFgUFkNVgi5UPI44FGGk4H/L56OXqf1AK5nqEsNYSUKrYiwQR4ckozRASOa4IJ3jApmD2xgU8UKuYiFiSEiisOCPURmqaIW4czhM40Eqdgs8xCFHE9m+mYN3KkPQqyjxq9dJiS/hlrWBJ12uFUX+g6PkguLvx2galO0QEF8Hyg7l7JLKP7i3FX3v+/sSprDZQ5ijxMtJo51sMHsAJ9pRKYmyPaj9m3e7n371vsl2Jo7J2Pa3m4OQw3aSd14/J+Uw28zYeX0vqJI7X/+x8+Bl5/azTGK22MZtOCOdZO/dZ2zejPiDWpqEjyRuwY9po3JEhchEQE6YbvonTDtv7u29+/ed19e7//uU7b8y"
set "OLLIE_GUI_B64_08=qfJ9noGlwCYFRL4NLbP4WASuCawP4hTsngq4AUmf9BZ6I3ut/wJWOzZ/KHr+kqfA1ipuNHDjlKcvsl/N0fNNerR/mfxs/uTc/GzU7Q44Ro1OqLDkkV0GfefpCvl5ALY1+oOyxPqRWMOiSn4OCoj+WPJfdsR+8uPXLYp/hjrIL7aXPIi/RPxK6v8BsxpKfklAAAA="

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
    findstr /C:"GUI_BUILD=5" "%WORK_DIR%\upload-gui.ps1" >nul 2>&1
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

>&2 echo Closing Telegram completely...
rem Do this before the first copy. It force-closes Telegram, including its
rem tray process, without closing any other program.
"%POWERSHELL_EXE%" -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%OLLIE_GUI_FILE%" -CloseTelegram
if errorlevel 1 goto :telegram_failed

>&2 echo Copying local files...
rem /E copies files and empty directories. Exclude the source repository's
rem metadata explicitly; copying .git into the temporary clone causes code 11.
set "COPY_SOURCE=%SOURCE_DIR%"
set "COPY_DEST=%WORK_DIR%"
set "ROBOCOPY_XD="
if defined EXCLUDE_DIR_1 set "ROBOCOPY_XD=%ROBOCOPY_XD% "%SOURCE_DIR%\%EXCLUDE_DIR_1%""
if defined EXCLUDE_DIR_2 set "ROBOCOPY_XD=%ROBOCOPY_XD% "%SOURCE_DIR%\%EXCLUDE_DIR_2%""
if defined EXCLUDE_DIR_3 set "ROBOCOPY_XD=%ROBOCOPY_XD% "%SOURCE_DIR%\%EXCLUDE_DIR_3%""
if defined EXCLUDE_DIR_4 set "ROBOCOPY_XD=%ROBOCOPY_XD% "%SOURCE_DIR%\%EXCLUDE_DIR_4%""
robocopy "%SOURCE_DIR%" "%WORK_DIR%" /E /COPY:DAT /DCOPY:DAT /R:2 /W:1 /XJ /XD "%SOURCE_DIR%\.git" .git %ROBOCOPY_XD% /XF upload-gui.ps1 >nul
set "ROBOCOPY_CODE=%ERRORLEVEL%"
if %ROBOCOPY_CODE% GEQ 8 (
    >&2 echo Robocopy returned %ROBOCOPY_CODE%; retrying with the PowerShell copy path.
    "%POWERSHELL_EXE%" -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%OLLIE_GUI_FILE%" -CloseTelegram
    if errorlevel 1 goto :copy_failed
    "%POWERSHELL_EXE%" -NoLogo -NoProfile -ExecutionPolicy Bypass -Command ^
    "$source = [IO.Path]::GetFullPath($env:COPY_SOURCE); ^
    $destination = [IO.Path]::GetFullPath($env:COPY_DEST); ^
    $excludeRoots = @($env:EXCLUDE_DIR_1, $env:EXCLUDE_DIR_2, $env:EXCLUDE_DIR_3, $env:EXCLUDE_DIR_4) | Where-Object { -not [string]::IsNullOrWhiteSpace($_) } | ForEach-Object { [IO.Path]::GetFullPath((Join-Path $source $_)).TrimEnd('\') }; ^
    $items = Get-ChildItem -LiteralPath $source -Force -Recurse -ErrorAction Stop; ^
    foreach ($item in $items) { $relative = $item.FullName.Substring($source.Length).TrimStart('\'); ^
    $parts = $relative -split '\\'; ^
    $excluded = $false; ^
    foreach ($excludeRoot in $excludeRoots) { if ($item.FullName.Equals($excludeRoot, [StringComparison]::OrdinalIgnoreCase) -or $item.FullName.StartsWith($excludeRoot + '\', [StringComparison]::OrdinalIgnoreCase)) { $excluded = $true; ^
    break } }; ^
    if ($excluded -or $item.Name -eq '.git' -or $item.Name -eq 'upload-gui.ps1' -or $parts -contains '.git') { continue }; ^
    $target = Join-Path $destination $relative; ^
    if ($item.PSIsContainer) { [void][IO.Directory]::CreateDirectory($target) } else { [void][IO.Directory]::CreateDirectory((Split-Path -Parent $target)); ^
    Copy-Item -LiteralPath $item.FullName -Destination $target -Force -ErrorAction Stop } }"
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

:telegram_failed
>&2 echo ERROR: Telegram could not be closed completely.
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
