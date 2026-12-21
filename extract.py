#!/usr/bin/env python3
import sys, os, zlib
from struct import unpack

# https://www.akeeba.com/documentation/akeeba-backup-joomla/jpa-archive-format.html

if len(sys.argv) < 2:
	raise Exception('Usage %s <akeeba-archive> [extract-path]' % sys.argv[0])

archive = open(sys.argv[1], 'rb')
magic = archive.read(3)

if len(sys.argv) > 2:
	target = sys.argv[2]
else:
	target = '.'

if magic != b'JPA':
	raise Exception('This does not seem to be an Akeeba Backup archive')

header_size, = unpack('<H', archive.read(2))
vmaj, vmin = unpack('<BB', archive.read(2))
print('JPA Version: %d.%d' % (vmaj, vmin))

entitycount, = unpack('<L', archive.read(4))
print('Entities: %d' % entitycount)

usize, csize = unpack('<LL', archive.read(8))

# Extra header fields (v1.2 spanned-archive marker, v1.3 extended sizes).
# Each field is a 4-byte signature, a 2-byte length (excluding the
# signature), and (length - 2) bytes of payload.
extras_left = header_size - 19
while extras_left > 0:
	sig = archive.read(4)
	elen, = unpack('<H', archive.read(2))
	payload = archive.read(elen - 2)
	extras_left -= elen + 4
	if sig[:3] == b'JP\x01':
		if sig[3] == 1: # Spanned archive marker (v1.2)
			spans, = unpack('<H', payload)
			print('Spans: %d' % spans)
			if spans > 1:
				raise NotImplementedError('Span support is absent (archive spans %d parts)' % spans)
		elif sig[3] == 2: # Extended size attributes (v1.3): 64-bit sizes
			usize, csize = unpack('<QQ', payload)
	# Unknown signatures are skipped (forward compatibility).

print('Uncompressed size: %d bytes, compressed: %d bytes' % (usize, csize))
print()

span_or_file = archive.read(3) # first entity block magic

while span_or_file != b'': # EOF
	if span_or_file != b'JPF':
		raise Exception('Invalid file header magic')

	block_size, = unpack('<H', archive.read(2))
	path_len, = unpack('<H', archive.read(2))
	path = archive.read(path_len).decode('utf-8')
	_type = ['dir', 'file', 'link'][unpack('<B', archive.read(1))[0]]
	compression = ['none', 'gzip', 'bzip2'][unpack('<B', archive.read(1))[0]]

	csize, usize, chmod = unpack('<LLL', archive.read(12))

	# Entity extra fields (timestamp, v1.3 long long file sizes, ...).
	# Each field is a 2-byte id, a 2-byte length (including id and
	# length), and (length - 4) bytes of payload.
	extras_left = block_size - (3 + 2 + 2 + path_len + 1 + 1 + 12)
	while extras_left > 0:
		extra, elen = unpack('<HH', archive.read(4))
		payload = archive.read(elen - 4)
		extras_left -= elen
		if extra == 0x0100: # Timestamp: ignored
			pass
		elif extra == 0x0200: # Long long file sizes (v1.3)
			csize, usize = unpack('<QQ', payload)
		# Unknown ids are skipped (forward compatibility).

	print('%s [%s] (compression: %s) %d bytes %o' % (path, _type, compression, usize, chmod))

	if _type == 'file':
		to = os.path.join(target, path)
		if not os.path.exists(os.path.dirname(to)):
			os.makedirs(os.path.dirname(to))
		data = archive.read(csize) # todo: memory
		f = open(to, 'wb')
		if compression == 'gzip':
			f.write(zlib.decompress(data, -15))
		elif compression == 'none':
			f.write(data)
		else:
			f.close()
			raise NotImplementedError('Unknown compression')
		f.close()
	elif _type == 'dir':
		to = os.path.join(target, path)
		if not os.path.exists(to):
			os.makedirs(to)
	else:
		raise NotImplementedError('Unknown entity type')

	span_or_file = archive.read(3)

archive.close()
