"""Exercise the actual DLL without touching Explorer or registering COM classes."""
import ctypes as c
from pathlib import Path
import unittest
import uuid

DLL = Path("build/SolverseMenu.dll")
PTR = c.c_void_p


def guid(value):
    return c.create_string_buffer(uuid.UUID(value).bytes_le)


def method(obj, index, *args):
    address = c.cast(obj, c.POINTER(c.POINTER(PTR)))[0][index]
    return c.WINFUNCTYPE(c.c_long, PTR, *args)(address)


@unittest.skipUnless(DLL.is_file(), "Build the native menu first")
class MenuTest(unittest.TestCase):
    def test_factories(self):
        menu = c.WinDLL(str(DLL.resolve()))
        factory_iid = guid("00000001-0000-0000-C000-000000000046")
        command_iid = guid("A08CE4D0-FA25-44AB-B57C-C7B1C323E0B9")
        for i, expected in enumerate(("Organize and merge","Extract pages","Split PDF",
                                     "Compress PDF","Prepare for upload","Export images")):
            cls = guid(f"7D7B810{i}-AF7D-4DA2-8252-B2C426FDD3BC")
            factory, command, title = PTR(), PTR(), PTR()
            self.assertEqual(menu.DllGetClassObject(cls, factory_iid, c.byref(factory)), 0)
            create = method(factory, 3, PTR, PTR, PTR)
            self.assertEqual(create(factory, None, command_iid, c.byref(command)), 0)
            self.assertEqual(method(command, 3, PTR, PTR)(command, None, c.byref(title)), 0)
            self.assertEqual(c.wstring_at(title), expected)
            c.windll.ole32.CoTaskMemFree(title)
            self.assertEqual(method(command, 2)(command), 0)
            self.assertEqual(method(factory, 2)(factory), 0)
            self.assertEqual(menu.DllCanUnloadNow(), 0)
