// IExplorerCommand server. Only resolve filesystem selections and start the editor.
#define UNICODE
#define COBJMACROS
#define INITGUID
#include <windows.h>
#include <shobjidl.h>
#include <shlwapi.h>
#include <strsafe.h>

static HMODULE module;
static LONG objects;
static const GUID base = {0x7D7B8100,0xAF7D,0x4DA2,{0x82,0x52,0xB2,0xC4,0x26,0xFD,0xD3,0xBC}};
static PCWSTR modes[] = {L"organize",L"extract",L"split",L"compress",L"upload",L"images"};
static PCWSTR titles[] = {L"Organize and merge",L"Extract pages",L"Split PDF",L"Compress PDF",L"Prepare for upload",L"Export images"};

BOOL WINAPI DllMain(HINSTANCE h,DWORD reason,LPVOID reserved) {
    if (reason==DLL_PROCESS_ATTACH) module=h;
    return TRUE;
}

typedef struct { IExplorerCommand iface; LONG refs; DWORD mode; } Command;
typedef struct { IClassFactory iface; LONG refs; DWORD mode; } Factory;

#define LIFETIME(T,I) \
static ULONG WINAPI T##Add(I *p) { return InterlockedIncrement(&((T*)p)->refs); } \
static ULONG WINAPI T##Drop(I *p) { \
    LONG n=InterlockedDecrement(&((T*)p)->refs); \
    if (!n) { CoTaskMemFree(p); InterlockedDecrement(&objects); } return n; \
} \
static HRESULT WINAPI T##Query(I *p,REFIID iid,void **out) { \
    *out=NULL; \
    if (!IsEqualIID(iid,&IID_IUnknown) && !IsEqualIID(iid,&IID_##I)) return E_NOINTERFACE; \
    *out=p; T##Add(p); return S_OK; \
}
LIFETIME(Command,IExplorerCommand)
LIFETIME(Factory,IClassFactory)

static HRESULT executable(WCHAR *buf) {
    DWORD len=GetModuleFileNameW(module,buf,MAX_PATH);
    if (!len || len>=MAX_PATH || !PathRemoveFileSpecW(buf)) return E_FAIL;
    return StringCchCatW(buf,MAX_PATH,L"\\Solverse.exe");
}
static HRESULT WINAPI title(IExplorerCommand *p,IShellItemArray *a,PWSTR *out) {
    return SHStrDupW(titles[((Command*)p)->mode],out);
}
static HRESULT WINAPI icon(IExplorerCommand *p,IShellItemArray *a,PWSTR *out) {
    WCHAR buf[MAX_PATH]; *out=NULL;
    if (FAILED(executable(buf))) return E_FAIL;
    return SHStrDupW(buf,out);
}
static HRESULT WINAPI canonical(IExplorerCommand *p,GUID *out) {
    *out=base; out->Data1+=((Command*)p)->mode; return S_OK;
}
static HRESULT WINAPI state(IExplorerCommand *p,IShellItemArray *a,BOOL slow,EXPCMDSTATE *out) {
    *out=ECS_ENABLED; return S_OK;
}
static HRESULT WINAPI invoke(IExplorerCommand *p,IShellItemArray *a,IBindCtx *ctx) {
    WCHAR exe[MAX_PATH];
    DWORD n=0;
    if (!a || FAILED(IShellItemArray_GetCount(a,&n)) || !n || FAILED(executable(exe))) return E_FAIL;
    PWSTR cmd=CoTaskMemAlloc(32767*sizeof(WCHAR));
    if (!cmd) return E_OUTOFMEMORY;
    HRESULT hr=StringCchPrintfW(cmd,32767,L"\"%ls\" --%ls",exe,modes[((Command*)p)->mode]);
    for (DWORD i=0;i<n && SUCCEEDED(hr);i++) {
        IShellItem *item=NULL;
        hr=IShellItemArray_GetItemAt(a,i,&item);
        if (FAILED(hr)) break;
        PWSTR path=NULL;
        hr=IShellItem_GetDisplayName(item,SIGDN_FILESYSPATH,&path);
        IShellItem_Release(item);
        if (FAILED(hr)) break;
        hr=StringCchCatW(cmd,32767,L" \"");
        if (SUCCEEDED(hr)) hr=StringCchCatW(cmd,32767,path);
        if (SUCCEEDED(hr)) hr=StringCchCatW(cmd,32767,L"\"");
        CoTaskMemFree(path);
    }
    if (SUCCEEDED(hr)) {
        STARTUPINFOW si={sizeof(si)};
        PROCESS_INFORMATION pi={0};
        if (CreateProcessW(exe,cmd,NULL,NULL,FALSE,0,NULL,NULL,&si,&pi)) {
            CloseHandle(pi.hProcess); CloseHandle(pi.hThread);
        } else hr=HRESULT_FROM_WIN32(GetLastError());
    }
    CoTaskMemFree(cmd);
    return hr;
}
static HRESULT WINAPI flags(IExplorerCommand *p,EXPCMDFLAGS *out) { *out=ECF_DEFAULT; return S_OK; }
static HRESULT WINAPI children(IExplorerCommand *p,IEnumExplorerCommand **out) { *out=NULL; return E_NOTIMPL; }
static IExplorerCommandVtbl commands={CommandQuery,CommandAdd,CommandDrop,title,icon,title,canonical,state,invoke,flags,children};

static HRESULT WINAPI create(IClassFactory *p,IUnknown *parent,REFIID iid,void **out) {
    *out=NULL;
    if (parent) return CLASS_E_NOAGGREGATION;
    Command *c=CoTaskMemAlloc(sizeof(*c));
    if (!c) return E_OUTOFMEMORY;
    InterlockedIncrement(&objects);
    *c=(Command){{&commands},1,((Factory*)p)->mode};
    HRESULT hr=CommandQuery(&c->iface,iid,out);
    CommandDrop(&c->iface);
    return hr;
}
static HRESULT WINAPI lock(IClassFactory *p,BOOL hold) {
    if (hold) InterlockedIncrement(&objects); else InterlockedDecrement(&objects);
    return S_OK;
}
static IClassFactoryVtbl factories={FactoryQuery,FactoryAdd,FactoryDrop,create,lock};

__declspec(dllexport) HRESULT WINAPI DllGetClassObject(REFCLSID cls,REFIID iid,void **out) {
    GUID id=base;
    *out=NULL;
    DWORD mode=cls->Data1-base.Data1;
    id.Data1+=mode;
    if (mode>=ARRAYSIZE(modes) || !IsEqualGUID(cls,&id)) return CLASS_E_CLASSNOTAVAILABLE;
    Factory *f=CoTaskMemAlloc(sizeof(*f));
    if (!f) return E_OUTOFMEMORY;
    InterlockedIncrement(&objects);
    *f=(Factory){{&factories},1,mode};
    HRESULT hr=FactoryQuery(&f->iface,iid,out);
    FactoryDrop(&f->iface);
    return hr;
}
__declspec(dllexport) HRESULT WINAPI DllCanUnloadNow(void) { return objects ? S_FALSE : S_OK; }
