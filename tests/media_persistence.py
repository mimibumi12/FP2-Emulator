"""Use real 1.01 menus against isolated media. Never use a Studio profile."""
from contextlib import closing
from pathlib import Path
import tempfile
import time
import sys

from native_playback import Session, live, wait, press, digest, picture, studio_image
from studio_card import media_paths


def seed_both(vm,folder):
    source=folder/'chart.png'
    source.write_bytes(studio_image.prepare())
    snapshots={}
    for medium in ('internal','sd'):
        vm.card.select(medium)
        item=vm.card.photo(source,reset=True)
        path=vm.card.file(item['id'])
        snapshots[path]=path.read_bytes()
    vm.start()
    wait(vm,'boot',live,45)
    return snapshots


def expect(vm,keys,frame):
    press(vm,keys)
    wait(vm,keys,lambda i,p:digest(p)==frame,20)
    time.sleep(.35)


def check_files(snapshots,removed):
    for path,data in snapshots.items():
        assert path.read_bytes()==data
        root=path.parents[2]
        assert (path not in list(media_paths(root)))==(root.name in removed),path


def cancel(vm,folder):
    snapshots=seed_both(vm,folder)
    press(vm,'p')
    pic=next(iter(snapshots.values()))
    picture(vm,('chart',studio_image.prepare(pic,preview=True)))
    expect(vm,'mddddddodo','ccfcbc9031')
    press(vm,'o') # cancel
    time.sleep(.8)
    check_files(snapshots,set())
    vm.control('restart')
    wait(vm,'boot after cancel',live,45)
    press(vm,'p')
    picture(vm,('chart',studio_image.prepare(pic,preview=True)))


def remove(vm,folder,internal=False):
    snapshots=seed_both(vm,folder)
    press(vm,'p')
    picture(vm,('chart',studio_image.prepare(next(iter(snapshots.values())),preview=True)))
    if internal:
        expect(vm,'LLL','bd073dca10')
        expect(vm,'U','74eaabeb4d')
        expect(vm,'RRR','90ed785ad9')
    expect(vm,'mddddddodo','ccfcbc9031')
    expect(vm,'ro','caf83bdab0')
    removed={'Internal' if internal else 'SD'}
    check_files(snapshots,removed)
    vm.control('restart')
    wait(vm,'boot after deletion',live,45)
    expect(vm,'p','caf83bdab0')
    check_files(snapshots,removed)
    if internal:
        assert vm.card.storage=='sd' and len(vm.card.state()['items'])==1
        print('Internal delete and reboot, independent recording target OK')
        return
    press(vm,'p')
    wait(vm,'back to live',live)
    new=vm.capture('photo')['item']
    assert new['name']=='FP_00002.JPG'
    press(vm,'p')
    picture(vm,('new',studio_image.prepare(vm.card.file(new['id']).read_bytes(),preview=True)))
    check_files(snapshots,{'SD'})
    assert len(vm.card.state()['items'])==1
    old=next(path for path in snapshots if path.parents[2].name=='SD')
    replacement=folder/'replacement.jpg'
    replacement.write_bytes(snapshots[old])
    old.rename(folder/'archived.jpg')
    replacement.rename(old)
    assert len(vm.card.state()['items'])==2
    print('SD delete, reboot, new capture, remount and same-name replacement OK')


def format_drive(vm,folder,drive):
    snapshots=seed_both(vm,folder)
    expect(vm,'mlddoouro','1b1a38c505')
    expect(vm,'muulllldo','d3e0866157')
    sd=drive=='SD'
    expect(vm,'do' if sd else 'o','89faf840df' if sd else '147fe08fdc')
    check_files(snapshots,set())
    expect(vm,'ro','9de5c6b31e' if sd else '40f8b59d70')
    check_files(snapshots,{drive})
    vm.control('restart')
    wait(vm,'restart after format',lambda i,p:i['live'],45)
    check_files(snapshots,{drive})
    manifest='sd.entries' if sd else 'internal.entries'
    assert vm.screen.with_name(manifest).read_text()=='[]'
    press(vm,'p')
    if sd:
        wait(vm,'SD empty',lambda i,p:digest(p)=='251c219333')
    else:
        picture(vm,('SD intact',studio_image.prepare(next(iter(snapshots.values())),preview=True)))
    print(drive,'format and reboot OK')


if __name__=='__main__':
    for case in sys.argv[1:] or ['cancel','delete','internal-delete','SD','Internal']:
        with tempfile.TemporaryDirectory() as d, closing(Session(Path(d))) as vm:
            if case=='cancel':cancel(vm,Path(d))
            elif case=='internal-delete':remove(vm,Path(d),True)
            elif case=='delete':remove(vm,Path(d))
            else:format_drive(vm,Path(d),case)
