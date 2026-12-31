"""Read the sparse configuration writes from the original S-R1840 V020 PLF.

Only the second section is configuration. The first contains a different
address space. Neither section is a capture of a mounted lens's replies.
"""
import hashlib
from pathlib import Path
from struct import pack, unpack_from
from zipfile import BadZipFile, ZipFile


DEFAULT = (Path(__file__).resolve().parents[3] / 'FP2-Analysis' / '原厂资料'
           / 'S-R1840V020.zip')
MEMBER = '4016V020.plf'
PLF_SIZE = 370226
PLF_SHA256 = '66953a9b881f7c9998c8880f20e644ec6435f1d03a559fd3af0abf9d8ff960f7'
CONFIG_SIZE = 0xc0000


def _read_plf(source):
    with source.open('rb') as stream:
        if source.suffix.lower() == '.plf':
            return stream.read(PLF_SIZE + 1)
        try:
            with ZipFile(stream) as package:
                entries = [entry for entry in package.infolist() if entry.filename == MEMBER]
                if len(entries) != 1 or entries[0].file_size != PLF_SIZE:
                    raise ValueError(f'Expected one original {MEMBER} in S-R1840 ZIP')
                return package.read(entries[0])
        except BadZipFile as error:
            raise ValueError('Invalid S-R1840 ZIP') from error


def _verified_plf(path):
    plf = _read_plf(DEFAULT if path is None else Path(path))
    if (len(plf) != PLF_SIZE or not plf.startswith(b'LENS-UPDATE-FILE-SOF:')
            or plf[0x35:0x39] != b'\x40\x16\x02\x00'):
        raise ValueError('Expected S-R1840 V020 PLF')
    if hashlib.sha256(plf).hexdigest() != PLF_SHA256:
        raise ValueError('S-R1840 V020 PLF SHA-256 mismatch')
    return plf


def load_config_with_mask(path=None):
    """Return (data, present), both bytes indexed by PLF configuration address.

    present[a] is 1 for an explicit byte (even 0xff), 0 for an omission.
    The latter has unknown runtime value and must not imply a lens reply.
    """
    return _config(_verified_plf(path))


def _config(plf):
    # Section 1 locator, big endian. Each record is u24 address, u8 size, data.
    pos, size = unpack_from('>II', plf, 0x39)
    end = pos + size
    data = bytearray(b'\xff') * CONFIG_SIZE
    present = bytearray(CONFIG_SIZE)
    while pos < end:
        address = int.from_bytes(plf[pos:pos+3], 'big')
        length = plf[pos+3]
        pos += 4
        if not length or address + length > CONFIG_SIZE or pos + length > end:
            raise ValueError('Invalid S-R1840 configuration record')
        # Preserve record order. The final FIN markers replace earlier 0xff writes.
        data[address:address+length] = plf[pos:pos+length]
        present[address:address+length] = b'\x01' * length
        pos += length
    return bytes(data), bytes(present)


def load_config(path=None):
    """Load the original ZIP or PLF, returning 0xc0000 bytes with 0xff holes."""
    return load_config_with_mask(path)[0]


def _program(plf):
    # Section 0 is a sequence of @@@@, u32 address, u32 length, payload,
    # and four trailer bytes. The complete PLF is already pinned by SHA-256.
    pos, size = unpack_from('>II', plf, 0x26)
    end = pos + size - len(b'00FLSPEOPSLF')
    pos = plf.index(b'@@@@', pos, end)
    image = bytearray(b'\xff') * 0x100000
    while pos < end:
        tag, address, length = unpack_from('>4sII', plf, pos)
        if tag != b'@@@@' or address + length > len(image) or pos + length + 16 > end:
            raise ValueError('Invalid S-R1840 program record')
        image[address:address+length] = plf[pos+12:pos+12+length]
        pos += 16 + length
    return bytes(image)


def load_boot_registers(path=None):
    """Run the V020 register-copy and version-init calls, returning 0xc00 bytes.

    Requires native/.venv's Unicorn. This snapshot is taken before the lens
    loads calibration, samples zoom/focus sensors or processes mount traffic.
    Program flash holes read as erased 0xff. No identity or status is injected.
    """
    plf = _verified_plf(path)
    return _run_init(_program(plf), *_config(plf))


def _machine(image):
    import unicorn as uc
    from unicorn.arm_const import UC_ARM_REG_SP

    vm = uc.Uc(uc.UC_ARCH_ARM, uc.UC_MODE_THUMB | uc.UC_MODE_MCLASS)
    vm.mem_map(0x10000, len(image)-0x10000, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
    vm.mem_write(0x10000, image[0x10000:])
    vm.mem_map(0x20000000, 0x10000, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    vm.reg_write(UC_ARM_REG_SP, unpack_from('<I', image, 0x20000)[0])
    return vm


def _run_init(image, data, present):
    import unicorn as uc
    from unicorn.arm_const import UC_ARM_REG_PC

    vm = _machine(image)
    # Port registers, SPI controller and receive window. Unhandled registers
    # retain writes, without injecting interrupts or patching instructions.
    for base in (0x400c0000, 0x43806000, 0x4039a000, 0x40414000):
        vm.mem_map(base, 4096, uc.UC_PROT_READ | uc.UC_PROT_WRITE)

    tx, rx = bytearray(), bytearray()
    reads = []

    def spi(cpu, access, address, width, value, user):
        # 0x27e54 sends 03 + u24, then clocks each data byte with a zero.
        if access == uc.UC_MEM_WRITE:
            if address == 0x4039a100:
                tx.append(value & 255)
            elif address == 0x4039a004 and value & 0x4000:
                if not tx or tx[0] != 3 or rx:
                    raise ValueError('Unexpected S-R1840 SPI transaction')
                if len(tx) > 4:
                    # 0x28170 subtracts 0xc00 from the PLF logical address.
                    pos = 0xc00 + int.from_bytes(tx[1:4], 'big')
                    count = len(tx) - 4
                    if pos + count > len(data) or not all(present[pos:pos+count]):
                        raise ValueError(f'Missing S-R1840 data at {pos:#x}')
                    reads.append((pos, count))
                    rx.extend(data[pos:pos+count])
                    tx.clear()
        elif address == 0x4039a200:
            cpu.mem_write(address, len(rx).to_bytes(width, 'little'))
        elif address == 0x4039a100:
            if not rx:
                raise ValueError('Empty S-R1840 SPI RX FIFO')
            cpu.mem_write(address, rx.pop(0).to_bytes(width, 'little'))

    vm.hook_add(uc.UC_HOOK_MEM_READ | uc.UC_HOOK_MEM_WRITE, spi,
                begin=0x4039a000, end=0x4039a200)
    # Two consecutive BL instructions: 0x5863c copies from 0x10010,
    # 0x281f8 reads the external flash and updates the register file.
    vm.emu_start(0x585be | 1, 0x585c6, count=250000)
    if (vm.reg_read(UC_ARM_REG_PC) != 0x585c6 or tx or rx
            or reads != [(0xb5c00, 3), (0xc03, 3), (0xc7f, 1), (0xcfe, 2)]):
        raise RuntimeError('Incomplete S-R1840 register initialization')
    return bytes(vm.mem_read(0x20000800, 0xc00))


def _execute(vm, start, stop, count=4096):
    from unicorn.arm_const import UC_ARM_REG_PC
    vm.emu_start(start | 1, stop, count=count)
    if vm.reg_read(UC_ARM_REG_PC) != stop:
        raise RuntimeError(f'S-R1840 routine at {start:#x} did not complete')


def _register_machine(registers, path):
    if len(registers) < 0xc00:
        raise ValueError('S-R1840 register snapshot is too short')
    vm = _machine(_program(_verified_plf(path)))
    vm.mem_write(0x20000800, bytes(registers[:0xc00]))
    return vm


def compatibility(registers, *, retracted, path=None):
    """Run the command 05 compatibility check after the body's register writes.

    retracted supplies the binary sensor state read by 0x4c910. The PLF omits
    the individual sensor threshold used by 0x4c8cc. Only register 2ff is
    returned, never a claim that the motor or lens has completed startup.
    """
    if retracted not in (False, True):
        raise ValueError('Expected a binary lens sensor state')
    vm = _register_machine(registers, path)
    vm.mem_write(0x2000e820, pack('<I', retracted))
    _execute(vm, 0x23d78, 0x23d7c)
    return vm.mem_read(0x20000aff, 1)[0]


def zoom_at_index(index, path=None):
    """Read a V020 zoom interpolation knot, in tenths of a millimeter.

    Supply an index into the lens's own table, not a physical angle or an ADC
    code. The individual calibration for those conversions is absent.
    """
    from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_R0
    plf = _verified_plf(path)
    image = _program(plf)
    lo, hi = unpack_from('<HH', image, 0x5b58c)
    if not isinstance(index, int) or not lo <= index <= hi:
        raise ValueError(f'Expected a zoom index in {lo}..{hi}')
    vm = _machine(image)
    config, _ = _config(plf)
    vm.mem_write(0x20001400, config[0xc00:0xcf1])
    # Decode the actual focal limits and feature bits from the PLF.
    _execute(vm, 0x4d360, 0x4d4e2)
    # Sample the exact center of this bin (remainder 1, divisor 2).
    # This is the input structure normally filled by 0x544f8.
    vm.mem_write(0x2000e67c + 0xc, pack('<HxxHxxH', index, 1, 2))
    vm.reg_write(UC_ARM_REG_R0, 0x2000e67c)
    vm.reg_write(UC_ARM_REG_LR, 0x4a411)
    _execute(vm, 0x4bbec, 0x4a410)
    return vm.reg_read(UC_ARM_REG_R0)


def serialize_status(registers, values, path=None):
    """Run 0x29fc4 on the 17 caller-supplied lens task values in idle state.

    The source words correspond to 0x2000a24c. The firmware selects offsets,
    lengths and byte order. No position, focus or ready state is inferred.
    """
    from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_R0
    if len(values) != 17 or any(not isinstance(v, int) or not 0 <= v <= 0xffffffff for v in values):
        raise ValueError('Expected 17 unsigned S-R1840 status words')
    vm = _register_machine(registers, path)
    vm.mem_map(0x40414000, 4096)
    vm.mem_write(0x2000a24c, pack('<17I', *values))
    vm.reg_write(UC_ARM_REG_R0, 0x2000a24c)
    vm.reg_write(UC_ARM_REG_LR, 0x298eb)
    _execute(vm, 0x29fc4, 0x298ea)
    return bytes(vm.mem_read(0x20000800, 0xc00))


def aperture_status(focal, position, path=None):
    """Return register values (204, 206, 222) for an iris encoder sample.

    focal is in tenths of a millimeter. position is the simulated channel 2
    feedback, not evidence of a physical move. Do not clip 222 to 204/206:
    the vendor encoder and nominal limit tables differ slightly.
    """
    from unicorn.arm_const import (UC_ARM_REG_LR, UC_ARM_REG_R0, UC_ARM_REG_R1,
                                   UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R5,
                                   UC_ARM_REG_R6, UC_ARM_REG_R9)

    plf = _verified_plf(path)
    config, present = _config(plf)
    wide, tele = unpack_from('>HH', config, 0xc46)
    start = int.from_bytes(config[0xc94:0xc97], 'big')
    size = int.from_bytes(config[0xc97:0xc9a], 'big')
    if not all(present[start:start+size]):
        raise ValueError('Missing S-R1840 iris table')
    low = unpack_from('>H', config, start+7)[0]
    high = unpack_from('>H', config, start+7+8*(config[start+2]-1))[0]
    if not isinstance(focal, int) or not wide <= focal <= tele:
        raise ValueError(f'Expected a focal value in {wide}..{tele}')
    if not isinstance(position, int) or not low <= position <= high:
        raise ValueError(f'Expected an iris position in {low}..{high}')

    vm = _machine(_program(plf))
    vm.mem_write(0x20001400, config[0xc00:0x1300])
    vm.mem_write(0x200085d0, config[start:start+size])
    _execute(vm, 0x4cb1c, 0x4cb98)  # Set up the original table pointers.
    vm.reg_write(UC_ARM_REG_R0, 1)
    vm.reg_write(UC_ARM_REG_R1, start)
    vm.reg_write(UC_ARM_REG_R2, size)
    vm.reg_write(UC_ARM_REG_R3, 0x200085d0)
    _execute(vm, 0x30a42, 0x30cd4, count=30000)  # Decode the three tables.
    # Both V020 limit tables have one distance row. The position conversion
    # uses focal and encoder only, so no focus measurement is necessary.
    vm.reg_write(UC_ARM_REG_R9, focal)
    vm.reg_write(UC_ARM_REG_R5, 0x2000a290)
    vm.reg_write(UC_ARM_REG_R6, 0)
    _execute(vm, 0x4b9f2, 0x4ba0e)
    limits = unpack_from('<II', vm.mem_read(0x2000a290, 8))
    vm.reg_write(UC_ARM_REG_R0, focal)
    vm.reg_write(UC_ARM_REG_R1, position)
    vm.reg_write(UC_ARM_REG_R3, 0x2000bc5c)
    vm.reg_write(UC_ARM_REG_LR, 0x4b94b)
    _execute(vm, 0x4cd40, 0x4b94a)
    return (*limits, vm.reg_read(UC_ARM_REG_R0))
