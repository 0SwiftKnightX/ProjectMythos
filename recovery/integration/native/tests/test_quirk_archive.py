"""Parser bounds and rejection tests using the original uploaded archive."""
from pathlib import Path
import sys,struct,gzip,unittest
ROOT=Path(__file__).resolve().parents[3];sys.path.insert(0,str(ROOT/'integration/native/src'))
from quirk_archive import decode_payload,decode_uncompressed,decode_uga,encode_uncompressed,encode_payload,ArchiveError
class ArchiveValidationTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.original=(ROOT/'extracted/assets/offline/lobby12.uga').read_bytes();cls.archive=decode_uga(cls.original);cls.raw=gzip.decompress(cls.original);cls.payload=encode_payload(cls.archive.payload)
 def test_truncated_payload_header(self):
  for data in [b'',b'\6\0',b'\6\0\0',b'\6\0\0\10']:
   with self.subTest(size=len(data)),self.assertRaises(ArchiveError):decode_payload(data)
 def test_unsupported_version(self):
  data=struct.pack('<h',10)+self.payload[2:]
  with self.assertRaises(ArchiveError):decode_payload(data)
 def test_truncated_original_container(self):
  for length in [0,4,8,12,len(self.raw)//2,len(self.raw)-1]:
   with self.subTest(length=length),self.assertRaises(ArchiveError):decode_uncompressed(self.raw[:length])
 def test_negative_thumbnail_length(self):
  data=self.raw[:8]+struct.pack('<i',-1)+self.raw[12:]
  with self.assertRaises(ArchiveError):decode_uncompressed(data)
 def test_nonempty_unknown_property_section(self):
  with self.assertRaises(ArchiveError):decode_payload(self.payload[:-4]+b'\1\0\0\0')
 def test_invalid_cardinal_index(self):
  # The first record begins after version, U7-prefixed original metadata, mode,count.
  offset=2+1+len(self.archive.payload.metadata_text.encode('utf8'))+1+4+2+6
  data=bytearray(self.payload);data[offset]=31
  with self.assertRaises(ArchiveError):decode_payload(bytes(data))
 def test_prefix_mismatch(self):
  with self.assertRaises(ArchiveError):decode_uncompressed(b'bad!'+self.raw[4:])
 def test_original_unchanged(self):
  self.assertEqual(encode_uncompressed(self.archive),self.raw)
if __name__=='__main__':unittest.main()
