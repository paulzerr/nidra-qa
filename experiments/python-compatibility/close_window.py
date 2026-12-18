import ctypes as C

lib = C.CDLL('libX11.so.6')
lib.XOpenDisplay.argtypes = [C.c_char_p]
lib.XOpenDisplay.restype = C.c_void_p
lib.XDefaultRootWindow.argtypes = [C.c_void_p]
lib.XDefaultRootWindow.restype = C.c_ulong
lib.XQueryTree.argtypes = [C.c_void_p,C.c_ulong,C.POINTER(C.c_ulong),C.POINTER(C.c_ulong),C.POINTER(C.POINTER(C.c_ulong)),C.POINTER(C.c_uint)]
lib.XFetchName.argtypes = [C.c_void_p,C.c_ulong,C.POINTER(C.c_char_p)]
lib.XInternAtom.argtypes = [C.c_void_p,C.c_char_p,C.c_int]
lib.XInternAtom.restype = C.c_ulong
lib.XFree.argtypes = [C.c_void_p]
lib.XFlush.argtypes = [C.c_void_p]
lib.XCloseDisplay.argtypes = [C.c_void_p]

class Data(C.Union):
    _fields_ = [('b',C.c_char*20),('s',C.c_short*10),('l',C.c_long*5)]
class Message(C.Structure):
    _fields_ = [('type',C.c_int),('serial',C.c_ulong),('send_event',C.c_int),('display',C.c_void_p),('window',C.c_ulong),('message_type',C.c_ulong),('format',C.c_int),('data',Data)]
class Event(C.Union):
    _fields_ = [('message',Message),('pad',C.c_long*24)]
lib.XSendEvent.argtypes = [C.c_void_p,C.c_ulong,C.c_int,C.c_long,C.POINTER(Event)]

def close_window():
    display = lib.XOpenDisplay(None)
    assert display, 'Cannot connect to X display'
    def walk(window):
        name = C.c_char_p()
        if lib.XFetchName(display,window,C.byref(name)) and name.value:
            title = name.value.decode(errors='replace')
            lib.XFree(name)
            if title in ('NIDRA Sleep Autoscorer', 'NIDRA'):
                event = Event()
                event.message.type = 33
                event.message.display = display
                event.message.window = window
                event.message.message_type = lib.XInternAtom(display,b'WM_PROTOCOLS',False)
                event.message.format = 32
                event.message.data.l[0] = lib.XInternAtom(display,b'WM_DELETE_WINDOW',False)
                assert lib.XSendEvent(display,window,False,0,C.byref(event))
                lib.XFlush(display)
                return True
        root,parent=C.c_ulong(),C.c_ulong()
        children=C.POINTER(C.c_ulong)()
        count=C.c_uint()
        if lib.XQueryTree(display,window,C.byref(root),C.byref(parent),C.byref(children),C.byref(count)):
            ids=list(children[:count.value])
            if children: lib.XFree(children)
            return any(walk(child) for child in ids)
        return False
    try:
        assert walk(lib.XDefaultRootWindow(display)), 'NIDRA window not found'
    finally:
        lib.XCloseDisplay(display)
