import sys,time
import src.constrained_text_screens as b
from src.hardware.microsd_mpy import MicroSDManager as SD, _Mounted
sys.modules['seedsigner_lvgl_screens']=b; sys.modules['seedsigner_lvgl']=b
b.init()
from seedsigner.controller import Controller
c=Controller.get_instance()
from seedsigner.models.settings_definition import SettingsConstants as K, SettingsDefinition as D
names=[(e.attr_name,e.abbreviated_name) for e in D.settings_entries]
ab=dict(names); a=K.SETTING__DIRE_WARNINGS
print('before', c.settings.get_value(a), 'abbr', ab[a])
SD.write_file('zz_payment.psbt', ('settings::v1 name=x %s=D'%ab[a]).encode())
SD.write_file('zz_settings.txt', ('settings::v1 name=x %s=D'%ab[a]).encode())
SD.write_file('zz_garbage.psbt', b'\xff\xfe\x81'*30)
# yes: refuse the settings once, then accept
want=['zz_payment.psbt','zz_garbage.psbt','zz_settings.txt','zz_settings.txt']; yes=[0,1]; last=[None,0]; t0=time.ticks_ms()
class Done(BaseException): pass
def read():
    s=b._current_state
    if time.ticks_diff(time.ticks_ms(),t0)>75000: raise Done()
    if s is not last[0]:
        last[0]=s; last[1]=time.ticks_ms(); x=s.context; print('  ',s.screen_type,'|',(x.get('top_nav') or {}).get('title'),'|',str(x.get('status_message') or x.get('text') or x.get('status_headline'))[:90]); 
        if s.screen_type=='main_menu_screen' and not want: raise Done()
        return None
    if time.ticks_diff(time.ticks_ms(),last[1])<600: return None
    last[1]=time.ticks_ms(); L=[i.get('label') for i in (s.items or [])]
    if want and want[0] in L:
        if s.selected_index<L.index(want[0]): last[1]-=500; return 'DOWN'
        print('  -> picked',want.pop(0))
    if 'Apply settings' in L:
        if s.selected_index<yes[0]: return 'DOWN'
        print('  -> answered',L[yes.pop(0)],'; dire warnings before that:',c.settings.get_value(a))
    return 'ENTER'
b._hardware_input.read=read
try: c.start()
except Done: pass
print('after', c.settings.get_value(a))
with _Mounted(writable=True):
    import os
    for f in ('zz_payment.psbt','zz_garbage.psbt','zz_settings.txt'): os.remove('/sd/'+f)
print(SD.list_files())
