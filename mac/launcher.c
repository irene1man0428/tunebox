/* YouTube Enhancer.app/Contents/MacOS/YouTube Enhancer: the app's own executable.

   It runs Contents/Resources/app/window.py with the bundled Python (Contents/Resources/python) inside this
   process, so that macOS sees the app itself (its name in the menu bar, its icon in the Dock) and not "Python".
   sys.executable is the bundled python3, which window.py uses to start the server (main.py).
   Built by build.sh:  clang launcher.c -I<python>/include/python3.X -L<python>/lib -lpython3.X */
#include <Python.h>
#include <libgen.h>
#include <limits.h>
#include <mach-o/dyld.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static void fail(const char *what) {
    fprintf(stderr, "YouTube Enhancer: %s\n", what);
    exit(1);
}

int main(int argc, char **argv) {
    char exe[PATH_MAX], real[PATH_MAX], contents[PATH_MAX], home[PATH_MAX], script[PATH_MAX], python[PATH_MAX];
    uint32_t size = sizeof(exe);
    if (_NSGetExecutablePath(exe, &size) != 0 || realpath(exe, real) == NULL)
        fail("cannot find the app's own path");
    /* .../Contents/MacOS/YouTube Enhancer -> .../Contents */
    char tmp[PATH_MAX];
    strncpy(tmp, real, sizeof(tmp) - 1);
    tmp[sizeof(tmp) - 1] = 0;
    char *macos = dirname(tmp);
    strncpy(contents, dirname(macos), sizeof(contents) - 1);
    contents[sizeof(contents) - 1] = 0;
    snprintf(home, sizeof(home), "%s/Resources/python", contents);
    snprintf(script, sizeof(script), "%s/Resources/app/window.py", contents);
    snprintf(python, sizeof(python), "%s/Resources/python/bin/python3", contents);

    PyStatus status;
    PyConfig config;
    PyConfig_InitIsolatedConfig(&config);   /* no PYTHON* variables, no user site-packages, no cwd on sys.path */
    config.install_signal_handlers = 1;
    status = PyConfig_SetBytesString(&config, &config.home, home);
    if (PyStatus_Exception(status)) goto error;
    status = PyConfig_SetBytesString(&config, &config.executable, python);
    if (PyStatus_Exception(status)) goto error;
    status = PyConfig_SetBytesString(&config, &config.run_filename, script);
    if (PyStatus_Exception(status)) goto error;
    /* Arguments after the program name go to the script (the Finder passes none). */
    status = PyConfig_SetBytesArgv(&config, argc, argv);
    if (PyStatus_Exception(status)) goto error;
    config.parse_argv = 0;
    status = Py_InitializeFromConfig(&config);
    if (PyStatus_Exception(status)) goto error;
    PyConfig_Clear(&config);
    return Py_RunMain();

error:
    PyConfig_Clear(&config);
    if (PyStatus_IsExit(status)) return status.exitcode;
    Py_ExitStatusException(status);
    return 1;
}
