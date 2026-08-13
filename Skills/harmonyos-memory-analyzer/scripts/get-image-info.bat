// 只需要设置一次
hdc shell param set persist.multimedia.image.dumpimage.enable true

set Folder=/data/app/el2/100/base/com.jd.hm.mall
hdc shell mount -o rw,remount /

hdc shell "cd %Folder% && tar -cvf files.tar files"
hdc file recv %Folder%/files.tar .
hdc shell "rm %Folder%/files.tar"

tar -xf files.tar
del files.tar
pause