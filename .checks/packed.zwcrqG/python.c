#include <Python.h>
#include <mach-o/dyld.h>
#include <limits.h>
#include <libgen.h>
#define TRY(call) do { PyStatus s=(call); if(PyStatus_Exception(s)) Py_ExitStatusException(s); } while(0)
int main(int argc, char **argv) {
    char exe[PATH_MAX], buf[PATH_MAX], base[PATH_MAX];
    uint32_t size=sizeof(exe);
    if (_NSGetExecutablePath(exe,&size) || !realpath(exe,buf)) return 2;
    strlcpy(base,dirname(buf),sizeof(base));
    strlcpy(buf,dirname(base),sizeof(buf));
    PyPreConfig pre; PyPreConfig_InitIsolatedConfig(&pre); pre.utf8_mode=1;
    TRY(Py_PreInitialize(&pre));
    PyConfig cfg;
    PyConfig_InitIsolatedConfig(&cfg);
    cfg.parse_argv=1;
    cfg.site_import=0;
    cfg.write_bytecode=0;
    cfg.buffered_stdio=0;
    TRY(PyConfig_SetBytesArgv(&cfg,argc,argv));
    TRY(PyConfig_SetBytesString(&cfg,&cfg.home,buf));
    cfg.module_search_paths_set=1;
    const char *paths[]={"/Frameworks","/Resources/python313.zip","/Resources/Runtime",NULL};
    for (int i=0; paths[i]; i++){
        char path[PATH_MAX];
        if (snprintf(path,sizeof(path),"%s%s",buf,paths[i])>=sizeof(path)) return 2;
        wchar_t *wide=Py_DecodeLocale(path,NULL);
        if(!wide) return 2;
        TRY(PyWideStringList_Append(&cfg.module_search_paths,wide));
        PyMem_RawFree(wide);
    }
    TRY(Py_InitializeFromConfig(&cfg));
    PyConfig_Clear(&cfg);
    return Py_RunMain();
}
