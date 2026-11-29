"""Fixed, read-only diagnostics. No caller-supplied code or command arguments."""
import os
import sys

_WINDOWS_MEMORY = """
import ctypes as c
class MemoryStatus(c.Structure):
    _fields_ = [('length', c.c_uint32), ('load', c.c_uint32)] + [
        (name, c.c_uint64) for name in ('total', 'available', 'page_total',
        'page_available', 'virtual_total', 'virtual_available', 'extended_available')]
status = MemoryStatus()
status.length = c.sizeof(status)
query = c.windll.kernel32.GlobalMemoryStatusEx
query.argtypes = [c.POINTER(MemoryStatus)]
query.restype = c.c_int
if not query(c.byref(status)):
    raise OSError('GlobalMemoryStatusEx failed')
print('total_bytes=' + str(status.total))
print('available_bytes=' + str(status.available))
print('load_percent=' + str(status.load))
"""

_WINDOWS_UPTIME = """
import ctypes as c
query = c.windll.kernel32.GetTickCount64
query.argtypes = []
query.restype = c.c_uint64
print('uptime_seconds=' + str(query() // 1000))
"""


def build_commands(platform=None, executable=None, is_file=None):
    """Return a fresh command map for an OS; discover only fixed system paths.

    The injected arguments support deterministic tests, not remote MCP input.
    Disk reports the volume containing the subprocess working directory.
    """
    platform = sys.platform if platform is None else platform
    executable = sys.executable if executable is None else executable
    is_file = os.path.isfile if is_file is None else is_file

    def python(code):
        return [executable, '-I', '-c', code]

    commands = {
        'kernel': python('import platform; print(platform.platform())'),
        'disk': python('import shutil,pathlib; print(shutil.disk_usage(pathlib.Path.cwd().anchor))'),
        'python': [executable, '--version'],
    }
    candidates = {}
    if platform.startswith('linux'):
        candidates = {
            'uptime': ['/usr/bin/uptime', '-p'],
            'memory': ['/usr/bin/free', '-m'],
            'gpu': ['/usr/bin/nvidia-smi', '--query-gpu=name,temperature.gpu,memory.total,memory.used,utilization.gpu,driver_version', '--format=csv,noheader'],
        }
    elif platform == 'darwin':
        candidates = {
            'uptime': ['/usr/bin/uptime'],
            'memory': ['/usr/sbin/sysctl', 'hw.memsize'],
        }
    elif platform == 'win32':
        commands.update(uptime=python(_WINDOWS_UPTIME), memory=python(_WINDOWS_MEMORY))
    for name, argv in candidates.items():
        if is_file(argv[0]):
            commands[name] = argv
    return commands
