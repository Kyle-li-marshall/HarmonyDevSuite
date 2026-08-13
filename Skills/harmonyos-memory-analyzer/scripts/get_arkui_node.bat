hdc shell "hidumper -s WindowManagerService -a '-a'"
@set /p windowId=Enter wdindowId: 

for /F %%i in ('hdc shell "find data/ -name arkui.dump"') do (
    hdc shell "rm %%i"
)

hdc shell "hidumper -s WindowManagerService -a '-w %windowId% -default' > arkui.dump"

for /F %%i in ('hdc shell "find data/ -name arkui.dump"') do (
    hdc file recv %%i
)

set data_time=%date:~0,4%%date:~5,2%%date:~8,2%_%time:~0,2%%time:~3,2%%time:~6,2%
rename arkui.dump %data_time%-%windowId%tree.dump

pause