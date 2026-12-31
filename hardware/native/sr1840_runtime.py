"""Continuously run the V020 Thumb application and its RTOS in Unicorn.

The 0x401 reset stub is outside this update. Enter the application at 0x20300,
including its original startup tables, task scheduler, communication task,
interrupt handlers and external-flash DMA code. No firmware patches or
intercepts of subroutine calls. Events are advanced at RTOS idle boundaries.
"""
from collections import deque
import ctypes as ct
from struct import pack, unpack, unpack_from
import unicorn as uc
from unicorn.unicorn_py3.unicorn import uclib
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
                               UC_ARM_REG_R3, UC_ARM_REG_R12, UC_ARM_REG_LR,
                               UC_ARM_REG_PC, UC_ARM_REG_XPSR, UC_ARM_REG_SP,
                               UC_ARM_REG_IPSR)
import sr1840


_FRAME = (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
          UC_ARM_REG_R12, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_XPSR)
_IDLE = 0x5861c
_SPI = 0x4039a100
_RW = uc.UC_PROT_READ | uc.UC_PROT_WRITE


class _ExceptionFrame:
    """Reuse Unicorn 2.1 native register batches across exception boundaries.

    reg_read_batch/reg_write_batch rebuild ctypes lists for each register
    on each call. The V020 core always stacks the same eight 32-bit values.
    Allocate the binding's full scalar width even for these narrower values.
    """
    _saved = (ct.c_int * 9)(UC_ARM_REG_SP, *_FRAME)
    _entry = (ct.c_int * 3)(UC_ARM_REG_SP, UC_ARM_REG_IPSR, UC_ARM_REG_LR)

    def __init__(self):
        self.regs = (ct.c_uint64 * 9)()
        self.ptrs = (ct.c_void_p * 9)(*(ct.addressof(self.regs) + ct.sizeof(ct.c_uint64)*i
                                      for i in range(9)))

    def read(self, vm):
        error = uclib.uc_reg_read_batch(vm._uch, self._saved, self.ptrs, 9)
        if error:
            raise uc.UcError(error)
        return self.regs

    def write(self, vm, ids):
        error = uclib.uc_reg_write_batch(vm._uch, ids, self.ptrs, len(ids))
        if error:
            raise uc.UcError(error)


def _reference(image, index):
    if not isinstance(index, int) or not 0 <= index <= 236:
        raise ValueError('Expected zoom index 0..236')
    # 0x504bc indexes a 17-halfword row at the high-resolution zoom knot.
    # Column 3 corresponds to the nominal far point. 0x332f2 removes the
    # 0x8000 bias on input. This is not a per-unit focus measurement.
    return 0x8000 + unpack_from('<h', image, 0x2104c + 34*index + 6)[0]


def focus_reference(index, path=None):
    """Nominal far-point code at one original lens zoom knot."""
    return _reference(sr1840._program(sr1840._verified_plf(path)), index)


def virtual_flash(path=None):
    """Supply neutral *virtual* per-unit tables only where the PLF has holes.

    V020 0x30518 and 0x3070a use a biased signed quantity (0x8000 = 0).
    The ROM supplies the nominal focus positions. No individual calibration
    or measured subject distances are available in the update.
    """
    plf = sr1840._verified_plf(path)
    raw, present = sr1840._config(plf)
    image = sr1840._program(plf)
    data = bytearray(raw)
    for start, size in ((0x1057, 0x108), (0x1300, 0x180), (0x2c00, 923),
                        (0x3000, 242), (0xac00, 1491)):
        if any(present[start:start+size]):
            raise ValueError('Unexpected overlap with V020 unit data')
        data[start:start+size] = bytes(size)
    # 0x30e94 reads dimension counts from a calibration field omitted in V020.
    data[0x1057:0x1060] = pack('>BBBHI', 1, 1, 1, 180, 0x7fffffff)
    # 0x4c916/0x4c950 read the retraction selector and threshold.
    # 0x4c8cc enables this ADC comparison when the selector equals 0xff.
    # Assign the lower half of the virtual wide-end margin to stowage.
    data[0x131c:0x1322] = pack('>HHH', 0xff, 256, 3840)
    data[0x13d4:0x13d6] = pack('>H', 128)
    # The missing 923-byte table contains 20 zoom knots, 10 focus positions
    # and two travel directions. 0x307cc supplies the 20 ROM indices,
    # 0x504bc uses the 17-entry rows. Seven extra columns are guard values
    # and limits, leaving columns 3..12 for the focus samples.
    knots = unpack_from('>20H', data, 0x1162)
    indices = unpack_from('<20H', image, 0x231b0)
    # 0x1160 contains the lens's four close-focus limits. The longer
    # distance labels are *modeled*, linearly spaced in reciprocal distance
    # as used by 0x50e2a. Not a measurement or copy of factory calibration.
    near = sorted(set(unpack_from('>20I', data, 0x118a)), reverse=True)
    distances = [0x7fffffff] + [round(6*near[0]/i) for i in range(1, 6)] + near
    data[0x2c00:0x2c2b] = pack('>BBB10I', 1, len(knots), len(distances), *distances)
    data[0x3000:0x3002] = bytes((1, len(knots)))
    # Identical directions (no per-unit hysteresis). Use the nominal
    # endpoint columns as well, so motion stays inside the V020 range.
    for i, (focal, index) in enumerate(zip(knots*2, indices*2)):
        row = unpack_from('<17h', image, 0x2104c + 34*index)
        pos = 0x2c2b + i*22
        data[pos:pos+22] = pack('>11H', focal, *(n+0x8000 for n in row[3:13]))
        pos = 0x3002 + i*6
        data[pos:pos+6] = pack('>HHH', focal, 0x8000+row[2], 0x8000+row[13])
    return bytes(data)


class LensMCU:
    """One powered lens, with isolated RAM, flash reads and IRQ state."""

    def __init__(self, path=None, flash=None, *, supply_adc=0x700):
        plf = sr1840._verified_plf(path)
        image = sr1840._program(plf)
        if flash is None:
            flash = virtual_flash(path)
        if len(flash) < sr1840.CONFIG_SIZE:
            raise ValueError('Incomplete S-R1840 external flash image')
        # 0..bff are the lens MCU's own registers, not part of external flash.
        self.flash = bytes(flash[0xc00:sr1840.CONFIG_SIZE])
        self.tx = bytearray()
        self.rx = bytearray()
        self.boot_reads = []
        self.dma_reads = 0
        self.pending = False
        self._frame = _ExceptionFrame()
        self._drives = None
        self._encoder = deque(maxlen=9)  # eight drive ticks plus their start
        self.initialized = False
        self.zoom = 0
        self._stowed = False
        self._ring_elapsed = 0
        self._phase = 0
        self._image = image
        self._counters = {}
        self._iris_enabled = False
        self._iris_origin = 0
        self.vm = vm = sr1840._machine(image)
        # Inaccessible boot ROM. 0x48322 reads 24 initialization bytes from
        # 0x3b4c; the last MMIO table entry at 0x61bac is a write of 0 to 0.
        vm.mmio_map(0, 0x10000, self._rom_read, None, self._rom_write, None)
        for high in range(1, 5):
            for bank in (0, 0x4000):
                vm.mem_map(0x40010000 + (high << 20) + bank, 4096, _RW)
        vm.hook_add(uc.UC_HOOK_MEM_UNMAPPED, self._peripheral)
        vm.hook_add(uc.UC_HOOK_INTR, self._return)
        for pc, callback in ((0x5d8fa, self._sp), (0x5d940, self._pend),
                             (_IDLE, self._idle)):
            vm.hook_add(uc.UC_HOOK_CODE, callback, begin=pc, end=pc)
        for addr in (0x40000110, 0x40002130):
            vm.hook_add(uc.UC_HOOK_MEM_WRITE, self._dma, begin=addr, end=addr)
        vm.hook_add(uc.UC_HOOK_MEM_READ, self._motor_queue,
                    begin=0x40114288, end=0x40114288)
        for addr in (0x401140a0, 0x40114120, 0x401141a0, 0x40114220):
            vm.hook_add(uc.UC_HOOK_MEM_READ, self._counter, begin=addr, end=addr)
        vm.mem_map(0x43800000, 4096, _RW)
        vm.mem_map(0x43804000, 4096, _RW)
        self.set_switch(1)
        hook = vm.hook_add(uc.UC_HOOK_MEM_READ | uc.UC_HOOK_MEM_WRITE, self._spi,
                           begin=0x4039a000, end=0x4039a200)
        self._run(0x20301)
        vm.hook_del(hook)
        # 0x48190 requests input 0x27 (ADC6). Outside 0x555..0x888,
        # 0x46a48 reports the supply fault to the camera via status bit 3.
        if not isinstance(supply_adc, int) or not 0 <= supply_adc < 4096:
            raise ValueError('Expected a 12-bit ADC sample')
        vm.mem_write(0x4005004c, pack('<I', supply_adc))
        self.set_zoom(0)
        if len(self.boot_reads) != 242 or self.tx or self.rx:
            raise RuntimeError('Incomplete V020 serial initialization')

    def _counter(self, vm, access, addr, size, value, user):
        # 0x44918 samples an elapsed counter during motor polling. This
        # advances on bus cycles, not on wall-clock time.
        count = (self._counters.get(addr, 0) + 1) % 128
        self._counters[addr] = count
        vm.mem_write(addr, pack('<I', count))

    def set_switch(self, level):
        """Drive the physical switch input. V020 debounces three samples."""
        if level not in (0, 1):
            raise ValueError('Expected switch level 0 or 1')
        self.vm.mem_write(0x43800000, bytes([level]))

    def set_zoom(self, index):
        """Set a virtual ADC sample for a nominal zoom knot (0..236)."""
        if not isinstance(index, int) or not 0 <= index <= 236:
            raise ValueError('Expected zoom index 0..236')
        self.zoom = index
        if self._stowed:
            sample = 0
        elif not self.initialized:
            sample = 256
        else:
            # Read the endpoints computed by 0x54984 from the virtual
            # calibration. 0x4a3de adjusts the top by a signed ROM offset.
            low, high = unpack('<hh', self.vm.mem_read(0x2000f66c, 4))
            high += unpack('<h', self.vm.mem_read(0x5cb36, 2))[0]
            sample = round(low + (high - low)*(index+0.5)/237)
        self.vm.mem_write(0x40050034, pack('<I', sample))

    def set_retracted(self, retracted):
        """Move the virtual zoom sensor to/from its stowed detent."""
        if retracted not in (True, False):
            raise ValueError('Expected a binary retraction setting')
        self._stowed = bool(retracted)
        self.set_zoom(self.zoom)

    @property
    def retracted(self):
        """Return the application result, which changes after sampling ADC0."""
        return bool(self.status[0] & 0x80)

    def turn_focus(self, delta):
        """Supply signed encoder edges. V020 decides whether to move the lens.

        With the tested FP2 ring mode 1, positive edges focus nearer. The
        camera can select a different direction, or disable the ring.
        """
        if type(delta) is not int or not 1 <= abs(delta) <= 127:
            raise ValueError('Expected 1..127 signed focus ring edges')
        vm = self.vm
        # 0x25e56 and 0x261e4 read the low 16 bits modulo one counter
        # revolution. GPIO A/B follow a quadrature (Gray code) sequence.
        count = (unpack('<I', vm.mem_read(0x4006101c, 4))[0] + delta) & 0xffff
        phase = (0, 1, 3, 2)[count & 3]
        vm.mem_write(0x43804018, pack('<II', phase & 1, phase >> 1))
        # 0x264d8 averages four 24-bit captures and 0x264f0 converts
        # the quarter-period using 6.25 MHz. Assume uniformly spaced
        # edges since the last sample. Ignore idle time beyond saturation.
        interval = min(0xffffff, max(1, self._ring_elapsed) * 25 // abs(delta))
        vm.mem_write(0x40061040, pack('<4I', *([interval]*4)))
        vm.mem_write(0x4006101c, pack('<I', count))
        self._ring_elapsed = 0

    @property
    def status(self):
        """Two raw status words written by the application, a98 and a9c."""
        return unpack('<II', self.vm.mem_read(0x40414a98, 8))

    @property
    def focus_reference(self):
        return _reference(self._image, self.zoom)

    @property
    def optical_reference(self):
        """Interpolated far-point code published by the running lens.

        0x50d64 builds the active focus curve in RAM, 0x50d86 selects
        this curve and 0x50dc0 reads its first distance knot. Use the
        nominal ROM value only before that table has been initialized.
        """
        first = unpack('<h', self.vm.mem_read(0x2000ee26, 2))[0]
        if not self.initialized or first == 0:
            return self.focus_reference
        return first + 0x8000

    @property
    def plane_reference(self):
        """Model the image plane at 500 mm, independent of motor feedback.

        On the virtual calibration axis 500 mm lies 1/5 of the way
        between 525 mm and 420 mm in reciprocal distance. Use the
        running V020 zoom curve. This feeds optics only, never a move.
        """
        a, b = unpack('<hh', self.vm.mem_read(0x2000ee26+4*2, 4))
        if not self.initialized or not a:
            a, b = unpack_from('<hh', self._image, 0x2104c+34*self.zoom+14)
        return 0x8000 + a + round((b-a)/5)

    @property
    def focus_position(self):
        """Current focus feedback converted to the unsigned lens code."""
        return unpack('<H', self.vm.mem_read(0x40114114, 2))[0]

    @property
    def focus_samples(self):
        """Raw six-sample hardware history in chronological order."""
        values = unpack('<6I', self.vm.mem_read(0x40114134, 24))
        return pack('>6H', *(word & 0xffff for word in values))

    def frame_samples(self, cycles):
        """Model the six position words shipped by V020 0x1e2ac..0x1e2fa.

        FP2 1002 0x1818ec copies frames newest first, in wire order.
        Its fallback at 0x17f7cc interpolates from the latest position
        toward the previous frame without duplicating that endpoint.
        Sample the actual drive path, retaining changes of speed/direction.
        """
        if not 1 <= cycles <= 8 or len(self._encoder) <= cycles:
            raise ValueError('Incomplete V020 frame history')
        values = []
        for slot in range(6):
            step, fraction = divmod(slot*cycles, 6)
            recent = self._encoder[step]
            older = self._encoder[step+1]
            # Match the AArch64 signed division (round towards zero).
            part = abs(recent-older)*fraction // 6
            values.append(recent-part if recent >= older else recent+part)
        return pack('>6H', *values)

    @property
    def slots_per_frame(self):
        """Number of drive periods configured for the current sync mode."""
        # 0x25226 writes the last field of the rate table at 0x5f874.
        slots = unpack('<I', self.vm.mem_read(0x40114310, 4))[0]
        if not 1 <= slots <= 8:
            raise RuntimeError(f'Invalid V020 drive period count {slots}')
        return slots

    def _motor_step(self):
        # Four per-channel banks. Firmware writes sample slots at +40..5c
        # (0x25998) and requests a latch via +18 bits 4/5 (0x25c74,
        # 0x44402). 0x26bfc reads the separate feedback registers.
        vm = self.vm
        vm.mem_write(0x40114280, bytes(4))
        # The driver's time unit is 52 (0x276d4). Use the configured
        # 0x40114308 period for one virtual drive clock.
        period = unpack('<I', vm.mem_read(0x40114308, 4))[0]
        self._ring_elapsed = min(0xffffff, self._ring_elapsed + 52*period)
        for addr in range(0x40114014, 0x40114039, 4):
            remaining = unpack('<I', vm.mem_read(addr, 4))[0]
            if remaining:
                vm.mem_write(addr, pack('<I', max(0, remaining - period)))
        if self._phase:
            # 0x5692a reads the phase via 0x449ce. In 120 Hz mode the
            # firmware programs two slots. Reporting a third interrupts
            # the focus ramp and makes V020 start its settling timer.
            slots = self.slots_per_frame
            if self._phase > slots:
                self._phase = 1
            vm.mem_write(0x401140a8, pack('<I', self._phase))
            self._phase = 1 + self._phase % slots
        for i in range(4):
            control = 0x40114300 + i*0x100
            feedback = 0x40114080 + i*0x80
            position = unpack('<i', vm.mem_read(control+0x5c, 4))[0]
            if i == 1:
                # 0x5444e reads the encoder value via 0x456b6 before
                # subtracting 0x8000. 0x40114420 holds the focus origin.
                focus = position
                position += unpack('<i', vm.mem_read(control+0x20, 4))[0]
                # 0x5168c precompensates moves for mechanical play. The
                # driver takes up slack on reversal before moving the glass.
                # The signed offset is read by 0x45334; 0x45358 selects
                # which direction bears against the reference flank.
                width = unpack('<H', vm.mem_read(control+0x28, 2))[0]
                side = unpack('<H', vm.mem_read(control+0x18, 2))[0] & 0x400
                low = position if side else position-width
                optical = min(low+width, max(low, self.focus_position))
                vm.mem_write(feedback+0x30, pack('<i', position-optical))
                position = optical
            if i == 2:
                # The iris moves to its stop with bit 5 asserted. Model
                # that falling edge as the encoder's new zero reference.
                enabled = bool(vm.mem_read(control+0x18, 1)[0] & 0x20)
                if self._iris_enabled and not enabled:
                    self._iris_origin = position
                self._iris_enabled = enabled
                position -= self._iris_origin
            vm.mem_write(feedback+0x14, pack('<I', position & 0xffffffff))
            ack = vm.mem_read(feedback+0x18, 1)[0] | 0x30
            vm.mem_write(feedback+0x18, bytes([ack]))
        # 0x5b508 configures the driver sample and history addresses.
        # Preserve the six latest encoder samples, oldest first. A move
        # can update fewer than eight drive slots; untouched slots are
        # stale and cannot be substituted for new position measurements.
        current, history = unpack('<II', vm.mem_read(0x40414b0c, 8))
        if (current, history) != (0x40114114, 0x40114134):
            raise RuntimeError('Unexpected V020 focus sampling layout')
        previous = bytes(vm.mem_read(history+4, 20))
        sample = bytes(vm.mem_read(current, 4))
        vm.mem_write(history, previous + sample)
        self._encoder.appendleft(unpack_from('<H', sample)[0])
        # Virtual focus home sensor at 512 encoder counts. No firmware
        # ready flag is supplied: the lens has to seek, reverse and settle.
        vm.mem_write(0x4011403c, bytes([8 if focus >= 512 else 0]))

    def _drive_irqs(self, count):
        for _ in range(count):
            if self.initialized:
                self._motor_step()
                yield 9
                yield 10
            yield 113

    def tick(self, count=1):
        """Keep the host run window open across up to one 8-slot frame.

        Feed the next IRQ only when the firmware returns to idle. DMA
        completions still take priority. No intermediate sample is skipped.
        """
        for start in range(0, count, 8):
            self._drives = self._drive_irqs(min(8, count-start))
            try:
                self._irq(next(self._drives))
            finally:
                self._drives = None

    def home(self, limit=128):
        """Run after command 02 until the firmware marks initialization done."""
        if not self.initialized:
            raise RuntimeError('Lens has not received command 02')
        for i in range(limit):
            if self.status[0] & 1 and not self.status[1] & 6:
                return i
            self.tick()
        if not self.status[0] & 1 or self.status[1] & 6:
            raise RuntimeError('Lens did not finish homing')
        return limit

    @staticmethod
    def _rom_read(vm, offset, width, user):
        return (1 << (8 * width)) - 1

    @staticmethod
    def _rom_write(vm, offset, width, value, user):
        if offset != 0 or value != 0 or width != 4:
            raise RuntimeError(f'Unexpected ROM write at {offset:#x}')

    @staticmethod
    def _peripheral(vm, access, addr, size, value, user):
        if access == uc.UC_MEM_FETCH_UNMAPPED:
            return False
        if (0x40000000 <= addr < 0x44000000 or 0x5dff0000 <= addr < 0x5dff1000
                or 0xe000e000 <= addr < 0xe000f000):
            vm.mem_map(addr & ~4095, 4096, _RW)
            return True
        return False

    @staticmethod
    def _motor_queue(vm, access, addr, size, value, user):
        # 0x44310 posts requests, 0x24964 waits for low four bits to clear.
        # Model consumption only. This does not provide position feedback.
        vm.mem_write(addr, bytes(size))

    def _idle(self, vm, pc, size, user):
        if self._drives is not None and not self.pending:
            irq = next(self._drives, None)
            if irq is not None:
                vm.reg_write(UC_ARM_REG_PC, self._enter(16+irq))
                return
        vm.emu_stop()

    @staticmethod
    def _sp(vm, pc, size, user):
        # Unicorn preserves the two low bits of SP on LDR SP, unlike Cortex-M.
        # 0x5d8f8 branches around this entry on task resume. Only the
        # initial context carries bit 0. No instruction between LDR SP
        # and 0x5d8fa uses the stack.
        sp = vm.reg_read(UC_ARM_REG_SP)
        if sp & 3:
            vm.reg_write(UC_ARM_REG_SP, sp & ~3)

    def _enter(self, vector):
        vm = self.vm
        frame = self._frame
        values = frame.read(vm)
        values[0] -= 32
        vm.mem_write(values[0], pack('<8I', *values[1:]))
        values[1], values[2] = vector, 0xfffffff9
        frame.write(vm, frame._entry)
        return unpack_from('<I', self._image, 0x20000 + 4*vector)[0]

    def _pend(self, vm, pc, size, user):
        # The core takes PendSV after CPSIE and the ISB at 0x5d93c.
        icsr = unpack('<I', vm.mem_read(0xe000ed04, 4))[0]
        if icsr & 0x10000000:
            vm.mem_write(0xe000ed04, pack('<I', icsr & ~0x10000000))
            vm.reg_write(UC_ARM_REG_PC, self._enter(14))

    def _return(self, vm, exception, user):
        # Unicorn reports EXC_RETURN as exception 8 instead of unstacking.
        frame = self._frame
        values = frame.read(vm)
        pc = values[-2]
        if exception != 8 or pc != 0xfffffff8:
            raise RuntimeError(f'Unexpected V020 exception {exception} at {pc:#x}')
        values[1:] = unpack('<8I', vm.mem_read(values[0], 32))
        values[0] += 32
        values[-2] |= 1  # Resume Thumb mode.
        frame.write(vm, frame._saved)

    def _run(self, entry):
        # A nonzero count installs an instruction counter in every block.
        # Keep it off the repeated drive path, but bound each idle wait.
        if entry == 0x20301:
            self.vm.emu_start(entry, 0, count=600000)
        else:
            self.vm.emu_start(entry, 0, timeout=500000)
        pc = self.vm.reg_read(UC_ARM_REG_PC)
        if pc != _IDLE:
            raise RuntimeError(f'V020 did not return to idle, PC={pc:#x}')

    def _spi(self, vm, access, addr, size, value, user):
        if access == uc.UC_MEM_WRITE:
            if addr == _SPI:
                self.tx.append(value & 255)
            elif addr == 0x4039a004 and value & 0x4000 and len(self.tx) > 4:
                if self.tx[0] != 3 or self.rx:
                    raise RuntimeError('Unexpected V020 boot SPI request')
                offset = int.from_bytes(self.tx[1:4], 'big')
                length = len(self.tx) - 4
                self.boot_reads.append((offset+0xc00, length))
                self.rx.extend(self.flash[offset:offset+length])
                self.tx.clear()
        elif addr == _SPI:
            vm.mem_write(addr, self.rx.pop(0).to_bytes(size, 'little'))
        elif addr == 0x4039a200:
            vm.mem_write(addr, len(self.rx).to_bytes(size, 'little'))

    def _dma(self, vm, access, addr, size, value, user):
        if addr == 0x40002130:
            if value & 1:
                self.pending = True
            return
        if value == 1:
            src, dst, _, ctl = unpack('<4I', vm.mem_read(0x40000100, 16))
            if ctl == 0xc480400 and 0x5e010000 <= src < 0x5e020000:
                vm.mem_write(dst, bytes(vm.mem_read(src-0x5e000000, 4096)))

    def _chain(self, address):
        for _ in range(64):
            src, dst, address, ctl = unpack('<4I', self.vm.mem_read(address, 16))
            yield src, dst, ctl & 0xfff
            if not address:
                return
        raise RuntimeError('Unterminated V020 DMA descriptor chain')

    def _flash_dma(self):
        # 0x45724 builds matched SPI transmit and receive lists in chunks of
        # up to 250 bytes. Control writes between chunks only set SPI length.
        tx = [(s, n) for s, t, n in self._chain(0x40002120) if t == _SPI]
        rx = [(t, n) for s, t, n in self._chain(0x40002100) if s == _SPI]
        if not tx or len(tx) % 2 or len(tx) != len(rx):
            raise RuntimeError('Invalid V020 SPI DMA length')
        for i in range(0, len(tx), 2):
            command = self.vm.mem_read(tx[i][0], 4)
            offset = int.from_bytes(command[1:], 'big')
            dest, size = rx[i+1]
            if (command[0] != 3 or tx[i][1] != 4 or rx[i][1] != 4
                    or tx[i+1][1] != size or offset + size > len(self.flash)
                    or not 0x20000000 <= dest <= 0x20010000 - size):
                raise RuntimeError('Unsupported V020 SPI DMA transfer')
            self.vm.mem_write(dest, self.flash[offset:offset+size])
            self.dma_reads += 1

    def _irq(self, number):
        self._run(self._enter(16+number))
        for _ in range(64):
            if not self.pending:
                return
            self.pending = False
            self._flash_dma()
            self._run(self._enter(16+139))
        raise RuntimeError('V020 flash controller did not settle')

    @property
    def registers(self):
        return bytes(self.vm.mem_read(0x20000800, 0xc00))

    def exchange(self, header, payload=b''):
        """Return (0x4a98, 0x4a9c, output FIFO) after this command.

        The bus peer shifts the previous output on the next transfer.
        This models complete frames at the mailbox, not bit-level signaling.
        """
        if len(header) != 16 or header[:5] != b'LDAFR' or len(payload) > 255:
            raise ValueError('Expected a V020 mailbox frame')
        if header[6] == 5 and header[10] != len(payload):
            raise ValueError('Incomplete V020 body write')
        vm = self.vm
        frame = header + payload
        vm.mem_write(0x40414440, pack(f'<{len(frame)}I', *frame))
        vm.mem_write(0x40414a88, pack('<I', len(frame)))
        vm.mem_write(0x40414a00, bytes(4))
        self._irq(4)
        if header[6] == 9 and vm.mem_read(0x40414a00, 1)[0] == 2:
            # V020 0x242ac requests the sync phase via 0x27b6c. IRQ 2
            # consumes this phase at 0x48628 and enables later ADC samples.
            self._phase = 1
            self._irq(2)
        if header[6] == 2:
            self.initialized = True
            self.set_zoom(self.zoom)
        length, flags, busy = unpack('<III', vm.mem_read(0x40414a94, 12))
        if length > 255:
            raise RuntimeError('Invalid V020 transmit length')
        return flags, busy, bytes(vm.mem_read(0x40414040, 4*length)[::4])
