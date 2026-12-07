#!/system/bin/sh
# LogBox installer: make CLI / boot scripts executable and keep WebUI files
# readable. KernelSU sets the webroot SELinux context automatically.
ui_print "- LogBox: setting permissions"
set_perm_recursive "$MODPATH" 0 0 0755 0644
set_perm "$MODPATH/bin/logctl" 0 0 0755
set_perm "$MODPATH/action.sh" 0 0 0755
set_perm "$MODPATH/post-fs-data.sh" 0 0 0755
