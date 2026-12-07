@echo off
setlocal EnableExtensions DisableDelayedExpansion

rem upload-to-github.bat
rem Double-click this file after filling in the CONFIGURATION block below.
rem The GUI is embedded; this BAT can be compiled as a single file.
rem It creates one ZIP with the source folder structure preserved and uploads
rem that archive to the configured server over HTTPS PUT.

rem ===================== CONFIGURATION =====================
rem Folder whose contents will be archived.
set "SOURCE_DIR=C:\PUT\SOURCE\FOLDER\HERE"

rem Optional folders below SOURCE_DIR that must not be archived.
rem Use a relative path from SOURCE_DIR; leave unused entries empty.
set "EXCLUDE_DIR_1="
set "EXCLUDE_DIR_2="
set "EXCLUDE_DIR_3="
set "EXCLUDE_DIR_4="

rem HTTPS upload server settings. Run setup-http-upload-server.sh first.
set "SERVER_HOST=195.170.163.58"
set "SERVER_PORT=8443"
set "SERVER_USER=root"
set "SERVER_REMOTE_DIR=/upload"
set "SERVER_ARCHIVE_NAME=source-upload.zip"

rem Leave blank to enter the HTTPS upload password through a hidden prompt.
rem Do not put the password in this BAT file.
set "SERVER_PASSWORD="

rem The HTTPS endpoint uses a self-signed certificate. Set 1 for first-run convenience.
rem For strict certificate verification, install a trusted certificate and set 0.
set "SERVER_INSECURE=1"
rem =========================================================

set "POWERSHELL_EXE=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"
set "OLLIE_GUI_FILE=%TEMP%\ollie-gui-%RANDOM%-%RANDOM%.ps1"
set "OLLIE_GUI_GZ=%TEMP%\ollie-gui-%RANDOM%-%RANDOM%.gz"
set "ARCHIVE_FILE=%TEMP%\server-upload-%RANDOM%-%RANDOM%.zip"
set "OLLIE_GUI_STARTED=0"
set "RESULT=1"
set "SERVER_URL=https://%SERVER_HOST%:%SERVER_PORT%%SERVER_REMOTE_DIR%/%SERVER_ARCHIVE_NAME%"

rem Embedded GUI/archive helper, split into short lines for Quick Batch Compiler.
set "OLLIE_GUI_B64_01=H4sIAAAAAAACA808bXMTR5rf9Sv6WNVJc0gTSbaxMUctxjbgOxNclggQQpGx1LZmGc1oZ0Y2LHEVmw2bQAjhNndJ5W3r2NsXLneQ7F5VQgIJVfdT7iwDn+4v3PN098x0z7Rk2cnunQtsaab76ef9pfuZ+RE5fnrh4tHTC4tzhydzXcu3OsUcgZ/zwYYdNtsX8rOOF9AGdega3Cul7vnUCumM32zb6zS6F/q2u3YhL64ue16ov7Nkhe0UvNNdx7NaJ8Kwm5qCl077ju5qQP0UFLy84Aa02fNpzsjl6jQs12FKMzzptSgpv0T9wPZcsgi4B2EuP+/7nj/TDOHakk9XqU/dJiWHSaEeet1CLjfTapUbV7owcyYIaGfFufKi1aGkfiUIacc8Y7stbyMwj3l+J9hh7JxvbQDmuVzoW11ylaGd79AgsNZwwfxFc/5yk3YRE7Ph1RmZRYMNC/0rYgKjdd2zWxfO61AwT3J4R73LF6an621voxhPk9crKVcLoAYkCC0/7HUJRYYU1AE7rXW0F4aeG8CSp/5+dzMXmp4L05gU4omc6E32u2mBWCXiz/h2SMtsfEyNNJxetkNSzW3mcvqVZ7pdxwaYNl/WtVYc+pId9CynHl5xaAAMH2UiaNWs1+nCV5jfoJfDZeq2KEpsjq5aPScs5lctJ6CggPlm0Lb8bt3r+UyxjhRyvQAG"
set "OLLIE_GUI_B64_02=CrU4pHyLlER/Nfpbm0vdV1A9lMt1eyuALAmo5dAWaTpWEJBTjmODQfbcFpcWmSb8Q44zt+vb62ATZMXzHNL21qkPgNgNDiw9X6hmIhngCeNhcdZzQ98TDDXRRpcs2w3Ja4pmsB916IzjsJFA2YJ7pjPirFNgMh37Z7Q15wGm9GhvFay4BDbTo8ahePIxx+LogQjizyZ+UseAnCk4QnAC5lHPB5nWATTMqSTDGtYKOge4iGsk12d7fgBaeVh8CMwTlttKbi/TAEHtP0xa6FCR11fJ6W4LPjC2LtM1G9l6iGwmk056vYDOuyH1UxOZhCIUyIK7bjk2gtLNX6TWOh0wn6npAACbOUUz0O3oEE7pgb1KimfsVtgmf0tq5LXXyAlqr7VD/GbEg64qUvVp2PPdBGuxMOcaLgI40HUbaAGM+ZVkMLeE4nHwqm27GWBkIV38dZi4dIPI14vGIAxwggn+ex60vBvQYqVE4B8no0yqpYgI+CwplYQgX0ywBKEZWnKQOTEtfwWTeo4zECcxzpyzgy7E4aICUhGQF9JmCKaOQvXtlpDVKZeZUJH9nl+nbjjjrwWEpiVGzYhJZr0DIbsNDGXR8jBRvpszYJszjm0Fh3RzZx2wHFgMQmhIDnPayI/JUat5adZzwDKmCb9pxpeMQ7nvK0cxre6B+h71e0GbrNqwLp+UXC0yhVf4+2PC"
set "OLLIE_GUI_B64_03=cDCP+V4HGLNSrE1MlEhtbLJEqlMThjJ2OjN2HMZWD4KSTNaMLDpL1CVeL3RslwpU4EpRu974QfhVHTdKZMysrI6soWMwPtHQSUlDJ1MaKonomI0uFhiIPCqRlJ6mBmO0YYMFIZnxmxnh8awFw5AVklX+R0hCujNcfCGEU/4pI8M0/2rAOaB8fMIYyDaOBIQWe83tMMUUqMRXzFmK/vWQbtoikL3bqctgipa75tBjEEvBTQaxb4iuF6uAOP6PpFcbl8RXGx8uEpEZYtZRIscgFJYSlpXEkiVBgMZjbOYKR+S0Fn9D0mK7NuY2RE1XystRStwSKa1NA3KkWNDmSC3HKZRIIZW04FXIg1Z7LsuyyXHIyKOSYsn3mpDDCZkdSZJVHBTdLEs5OqnbDvDcuYI5gO32aCo/ONMGdMunVn4CzIYoB0m1gMIy8bLtIvLR6ohs9HmOBpcw4zcEowzMIWOcMd7HSGPm59CQOlFSDrwmxbwVAtXdkOUKJP5WdkIylnzfv9+QFDTf5chR1JEjRQ1nDCVyJOPNWZAzQKc/JRUjpfJsZLy+bkSSSJ/wgjBhArED4noh8Xuui6IrKLM2NTFb5wuAHdSCpD1GlwDbE9TTyKjFTZxNIsdjDVhoxQBM+FwGfUPtVBQDJgxBN11HRD8/Io02JRGiHesKaWOyhHUExNMVGm5QcOXU7XWoz7J/"
set "OLLIE_GUI_B64_04=Akmdgp05ACaYlOWQZps2LwEcx9uA9KsJsTkgG20agp4SKFWAUw7okU87EKNhQUjC1qk5gI7kUx2LtXLdobRLyifBl9tQ8Xroa8YrFTk1yHPI6GOHahjTmXhspF1roao7eZt5M2kkeQ1ckD8P4laMDmS0aZDyTzyQPFpZDCFs+8CIfbHCNb2e02I6t0KhUIEsB+qV2L5McJrRQksLc8E0w2CfTKBWjTesQAOsoJg0sgIKbqfXoi3cp4ickLQNwgrYJfwOAPziSZC8FXqgrlCts/LiQjIs2pZAUMKBcAEEUeF3fuGUieEUykdY+1hPRGI2QxICH28uUncNYwOIYEwRQQwvGtnw7c682yoWXikYMmckb3qkmKfu+vT82dnF03PzF+cWli9CSpu5VtNcG9NcGzeGe90yyjPiyPT0QvAiEHvKP9MGUdW7VpMW8xfBz6aApPUoY1b51R5L7AYwsvh3oG1lljZGTIJljAwYxmUENZDHukX5jAyvBzucxEfyuRqbVmNMgwZheSGIdJIR8oOoZLLXxi57jL/nL1zIK+ovK23iwak0hLlxZY6RKvvYUub8T3tQVKpzS+Q8z1vYtolvB2wb5ZTfQie5sObCgrNWQMFneGqSzkEyfxecsdFeFJT2ExDFqMANbdnJGZfJkxT5YZGsCOtFulHmOZLY0PzhvEdpz7Mhh4GciEUpWZoo"
set "OLLIE_GUI_B64_05=GWaSRaZiTLHKi2CLvuVwc2GsZDdYToi5FYYjX+GYcN0iM2zZPmgRItTyKM8aIGYG4TSHpvjo/xMfyAZSxcFHEVB1+2VGvYCUIDGIVxKTZZwgUEGBWV6ArGvwhOGJi+DW8F1kYCBquQ+ROxLzbiZgBUj5HSEbi+svGBCFyAksdSNnFd1SLqrZWmY2ChiXQPvrQsWr2rLEitQ2sZiGuwwwlR8tgI3pR800MXGBccvUarEEQD+uDpUMgnvRc6mRwVlgKzPnZbsrzBlmQc2WQl8hNrukHpJCkjop3iNO8iuQS6Kns23baWk0Sqh/pEzLeNgRaLTK0KTkuAJz5GwpXemgi0MirOIcE62WV1OqHanGpounTVGzpUKhyhOfOqAgXOuU9cx6b4V7upSDMJj5sxCRDcz5LkYOBBYDLgddB1LvwiuvFLJ1E1uSkweVU6HHDqXKaz3b7AbVAoanCGS5yd1kQArmmh0WdkGxguDP7C5bT0HRp10HEiWGJOTPLwzCdKm+ECTuWoNB7PyjdUzwkzySAlRjYNoTYbX/cGZ1fa7DT6UiGzG5vs+74C+KETBjbxpBEQiyZxjsUsYEpc+LdJ06zCWFdsdyUhpiu91eqPF/8QCvFw4foS9hU4BTrhF9V1HV8Cx/MkszXpjMtRpDFwTyu1caXlGBYAzRQ1auOlcGqBCjGRJ7qqI0UH3kQcn+"
set "OLLIE_GUI_B64_06=9QhqlFpMomjgWjLVoy61qc33sjxIoSM0MI1KrJnZ5Td3AKWnTb07EOymkpOCH1inftjwyrM934Fvq/baS5bTU3PTOFtkt0TwEYluYV8BMmp+x1zmLqjIEmz0Q0ZyaR+7tA983n6cpKCx4K57l6Akx/N55j1/mNRYaTTYC4C4hWBPk+NOA6XbIO402FW6HZUMSca9SK1VXbIdjczk2OLGPkl5cd3hRTdwQC2wdhgeaCuAwolGY6lOeGQkLSm7tXGnL9pwEZuHUQkAXMIymqU1XqeDm2h4yaSXB6XDec7aJSsINjy/xU7+IBTzrR4Fh64YUsAMuM5m8XowJzIAfnvJs9lBKrji5R7EHYiFC3jB69apv25DTmmetPygbTnshD8B0/CO1hvLxRRChgp9WJYsjRlh6aXQj/o/+LopAoyhHmuEBV6G68d8SneEvrNKRZN31JOYBbg3h5rc9b11G7JFjZ5w15UpFxu008UAiqFS2xiTb7KJeGjDk2jFpxYLvYBJH31ccbCz5IqPjm2aecOERKOUBsizw1WbtRXsADeyWQ0YZho7TUfrNVI9MnFciRxRJpDILMFczhYDC5oIJWUorKqacRw2sShJpaSAhKwLz6HM041jU/Ng+i2uKVg6ieLGyOkOHHhgwG3dsE3JywtL7OSacI1ZOt2QTh7+muuEGZ1IlVctG0JoOWAHQfih"
set "OLLIE_GUI_B64_07=7W2UWdcSfOG4yWqk8mlxpt6YP7vQmD01N8/icOZsRHheRXlxSQqqC1kz81q8zaiJR+QKxH27yCoGBYcE8zRmg7cYJKPR7jCkzsw0ote7MZZfML4pjYARYgNOxZJGrEoyX24WjOZnN9HEXozUPkjK8v6J3D6oWybpIYzWyGYj5WgxGRgpg3mRqNUQvqELiHsMSTmyr2m1wVBFIR80fbsbTjfxmJp5II4Dtjus+Xgwiz4tdTzKzrTBZuJTbXY4fKBExircdk5A1AMU8GeE2exM/GCJTIhmmyXLpQ7Z1eypEhmfkmbPWf6lkWZXK4D5OEA4wGfzBqpR18ZmiAOTJXLwIJ+NjoWMjvkY66UADGoTonfjZA+P8EYFUMX1qwemsKtDUI/7TG44KoCDVVgbT/KrU4L3xz2ntQsK5I4Szn3bvbSL+YyAMdSeyXEjs1t92l60VkAV9Ml4lOeyroLkMmQEF/Jn0xfOpS+wPob0Rd7QIF3VEpBnf6RRq2CkMFu03YFKDQSAvQ+sjQ9Gi86+wUNws3Ct51j+MIQg/3HDuLsDag6p9WPH0dPTJ+1Wy6GLdFU9AXQY3w8zKYjDLW37BJOPNMVkFgD+GP/K1xc93oiqwYolcVEEPgvB+pwhzxRcTc/Cy9EkLksixKfMPoYHKayTC5BiH+S7SZ/XYGVt+JYbdFkTmApYy2K8LNAqnLSb"
set "OLLIE_GUI_B64_08=vhd4qyE5ZwFq5PQClKBMS/APithIs46JBlGNZSSPAL8+oIU3qgPl0TO90OOdVzbbTOQnQvIZERunsTrugPVW9xcwr1gq2ZGq9oluV25P0hdJLoMn8D12Reu7jO6dtZ7xR5qyJ+3mM/eq3Xy2rL8J25QRCldkJimawAYrmoAnNLOW31qGzFKvCVrWiD5nPMFFiyll3fWs1VUPU9TdnWGapVcXNi3mgpLPmLEbikTc5KsvSv4tijJl5rsi/Ej5LERFUj4HEiNl3vVWrUyQsmh6q02SV2PMynz51OI8mJeZiA+aExyBdcR2yPK8csLFawfU1YuCp2bc4js+YQzHR2JNgkZO2voWEIXUAmzWLCo8MnYcnRBkKCqVXGd5Jjb3jWBa+JsPjkJJ4el3t/vXf/H843vkP78i2++/ufXoy62HN7ce//P27T/03/qy/+4XBTGDnacseYGdssXsEspIPOpiTZH1pk+pK4DhsFF8Smocpjf2Zdqq29g3KWCdtC6zfv+j3uXEE4tbtivfYk6c30H/XW9a/IRx4PLKqMipcQCzjg1k7exhDk5BAjdVg9ydz1O8iqrSSVmQcGmo7UWj9hYsqxV8GqXNq4nDSnQCC6mgfVQi8wAqYmM4CKaTUJHCixcnOaHTnFOKRvP1cOXQDpnks3Za0CsiolVjXqM6HiF2oJIgNl4TVqr3GAw0t9Ta"
set "OLLIE_GUI_B64_09=GHxgilccliEehXwd5Bb0VobguvXNPzz9t8/7d25t3/8dGlH/wY3+9XuA+LPv3mNG9fm7Ww+vbT38rH//g2c3X3/+i2+3P7nRv/2o/9s3GEVjVaRo4kBE0aREUW1iKEWyD6xWIqZzDqfYzggwhg6JyETZrPgWK0419J5aXFyYJy9AaXZgkhEwOcl0BSUjPPlk4snHxodSwCoiQUBtdJlEMJN8vDhyOr7MA/0wTjDq2aNanutSFrIxWmeNpDbOtLEW28n4RC0RHkQ4gedAcxGQZFdYHCW7krygMcTYVPwNmaDGYI1+9uTX27d/t/Xk7vbPPy8koRoFJKiUVHSsMlTAomQWIt6N2QmqVBIG0teINJd3AojwtvN+NbYy1k+dXp5lnYy4aw3e55PPnl9/5+m3Dwpkk1CIJtjDqg4kmzmpMYlteUrNSeNxd5KKTuG/rv2ebSFL0zJNDAow8GmscufMKMp5Y1k8WJNW0nKUYwEd7/Rv3u1/eO/pzS+3r/0cRMnzn0L/qz9xApm/+uSL/qfXnn9059kH7xaYKxoTA4cI1NgbRtyjp9HB7V5A5Omj97Z//cbWk0+f/tOHDJGpyWGIHJe0ZLeM+eYOjzD9334doyGLiml7da9EMtfff+fdZw8eJETy/WMgE6nt33776eN/7d+6zuisTkyMwvFc3ucnOXpfNFH5f+6MJOyNmJah"
set "OLLIE_GUI_B64_10=bujOs7u3nn/6m+1Pn3xfN8R2zvbuhCTU9UQl7ocvG4RW2Au46A8Trf7IwkyUhxOdMdjvrm9/8g0zkvs34Ev/k19u37rx/FcPRjBYtJOhiqxHRCRf9+72H78rIXLnNmRiItnZT7ZvvN2/ee/Zg7vbH3wpTNaIeYBAQUeskO6FDwxmhg9ffATOuf/4Wv8PbxeEle6Btucff/n8V38EjkJimQCHRO35R//49Mab/bcebd++8ezOt7w4wt9v/XIUS0UtQyVoUX6dF0oa1X76+tf9Nx9tPbzf/+2DWJacLE74f197nV/cevj29vtfP/3oDY4zFGpbjz96+vi97eu/AQTh7v88vtW//h/PP7j/9LMP+u/+y9bDd2BA/9s/9t97R86iAWAhshBI2VjGNjYRu4qpccmUpkZKN79PDsYrwmHOQmKhZFa+9Li6Uu6mH0bXzTBFV12BvdmggdrJbxS0o0XM3sfF8qrLBbNPO3bELaqxqYkSGTtYM7RAdq4la3igUsO6TTd/z3XgVImMUgVlVxxSyzKvo8cyqWlHO37iD3QO0ZXsKpLKUMfqBrR1wmbM0dWat26AGSVWCB5OMkRedE4wezlQjYu0cake3qHEUaym+ueylyy1WR5EbljDhEplmv1TyK1M6cgdnxo94Yf69S9S00X80RFsvmQHuKWf7A2NysWoIS6h0HaXpF1suRAc"
set "OLLIE_GUI_B64_11=4yzDypezbKKWsKya1PHDky92svpnS8DSZEikYQez3XRYm0y0IqDp8AQXzJm61Leb5qIdhOKBoQvCqRgKfxjPeLNNIV8xK1VsDMQPtejDhPhQrYgPtYmC5F6g8vY6EhbL7EJmraBrbbiga71Oz8FmPXzKVs6+fDS6ZDcwvuF1N9iDn5Lzsa011wtC9raD6H68Xlb4yMuL/D0K8tZ9PmDHRfh0XPRihWhbfE08rc36daOb8TPc6pjMCxfOD3rlizoSEI5fxpCCyF/DIPCTXrWgbtrvNXocHCV4yAtFj/Jn4lz8WH90NqOr91TSpMffC3GCRDBPJjxrkzMlPB+UiC2pGOFZvwnh9aBZMTKMSTXcKhOle+KA0HYpvu5BkwtQV08bN2dAIV5cIRFbq4oRXNEMgs9mCpEmW9HJ6QUbYigIZRBFlR5B7OBEAs+xArZlPKq0pWe+hWthD5mk3Y2hduvZu9COCIYptDkGo9OOZDQ/B0uIL0nrAnEB86IXkvFndRfPGRqsU0qyqTJZurtppA6FZ5lvEWwSG0cbTJLAiJO83/GkdbmIRwlZf5QWv5B6x7p8NjUfG0oE4DKZFF0x+ctS9sbdr/kiJAUs+WJQDOlwTcn0Ind/Xjc9hSsfyR8kFw3V+abIA/lWmhbEuBG/sUBb0ycbdJqN5U2lmf18N2j2IAJ0RPw6kqgeY1SLvS7q"
set "OLLIE_GUI_B64_12=Qv5yfPmcdHlsInnYvktZcIluFSvmeA2bNTU08HdQFQ3yNwQi3ZTU/rjUtgIqQxk++wDOjifP+fZqqKIA+cYoKExIKEQJIRdt8t6qKKVvxgfem3I7m+XaHYtvunbio6Nh545s3IDpvC0ZEAA4Y2ODBmHMbdjNSyLkJg8xqRFfdifS+yiiXmKR10k6HCcE5jy/xwe2vR7r12On5JEFHXM8D+KoAGI2vNByTuBAYR+63DPa+L2KyfXm9NUq/1PDP5Brr4qlSjFueGQJBYN8pc7f5JBTVsnkP/sTogYwWHqcdgCM8hrleSse/mR8dfQSCCckoIqZ9w9mx2PSWUz7N0n9huZyktz461RAo6jsqjJ4keohIkYhIZXoW7msvmIlcrQaUOf5jAvZ0absC+Sr+zVXmYPQwDirhXEWYQgdgyReilXcReyXgigs+AIZgyzaQHNOLjN/kEu9GyaZg4cSxaGRQ1Qq+6FWyTwDmOU47zyeCYVUDP1ryLILym+VY2FQt0OAtg6Y7crYNZm/8hB/1t6XKRtb3IU6aqwcC+1sgTlgcKYc1aKo24N6/uY72+9/8arLdyb26ciOtptjl8N3krce3sd0mG9mbD28HWfJ/a/+1L/zef/mvUIGWmrjNoHIgDx78jGHW5Bfs8mC8J7YLdkxK1T2KBAdC/Cc683onGvr0e1nTz7cenht+9/v8v1X"
set "OLLIE_GUI_B64_13=zlWxzzMyFzhQmCi2oXUan/LAdYn0UYyCd6iAGWD4ZJ32reLV4Qt43RT8hPXipgiBnRXaatHW8Z69xN+lx0422aH+RXz777GFxXnV7HY4QFUBGjx4DHyaIT18tFcmpLEe+aGGTcbQYS/IVd/jutwD/4vsN3L/C50k0ZENWQAA"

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

>&2 echo Uploading the ZIP archive over HTTPS PUT...
if "%SERVER_INSECURE%"=="1" (
    "%POWERSHELL_EXE%" -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%OLLIE_GUI_FILE%" -UploadHttp -ArchivePath "%ARCHIVE_FILE%" -HttpUrl "%SERVER_URL%" -HttpUser "%SERVER_USER%" -HttpInsecure
) else (
    "%POWERSHELL_EXE%" -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%OLLIE_GUI_FILE%" -UploadHttp -ArchivePath "%ARCHIVE_FILE%" -HttpUrl "%SERVER_URL%" -HttpUser "%SERVER_USER%"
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
>&2 echo ERROR: HTTPS upload failed.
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
