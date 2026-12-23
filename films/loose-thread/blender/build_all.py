"""Rebuilds every model: python3 blender/build_all.py  (needs Blender; set BLENDER to its path if it is not in /Applications)"""
import os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__)); B = os.environ.get('BLENDER', '/Applications/Blender.app/Contents/MacOS/Blender')
if not os.path.exists(B): sys.exit(f'Blender not found at {B}')
subprocess.run([B, '-b', '--factory-startup', '-P', HERE + '/build_props.py'], check=True); subprocess.run(['bash', os.path.join(HERE, '..', 'tools', 'build_chars.sh')], check=True)
