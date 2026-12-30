#!/usr/local/bin/python3
# encoding: utf-8

import functools
import logging
import logging.handlers
import argparse
import datetime
import pathlib
import hashlib
import enum

class _SingletonWrapper:
    """
    A singleton wrapper class. Its instances would be created
    for each decorated class. 
    """

    def __init__(self, cls):
        self.__wrapped__ = cls
        self._instance = None

    def __call__(self, *args, **kwargs):
        """Returns a single instance of decorated class"""
        if self._instance is None:
            self._instance = self.__wrapped__(*args, **kwargs)
        return self._instance

def singleton(cls):
    """
    A singleton decorator. Returns a wrapper objects. A call on that object
    returns a single instance object of decorated class. Use the __wrapped__
    attribute to access decorated class directly in unit tests
    """
    return _SingletonWrapper(cls)

class StderrHandler(logging.StreamHandler):
    def __init__(self):
        super().__init__()
        self.setFormatter(logging.Formatter('[%(process)d] %(message)s'))

class FileHandler(logging.handlers.WatchedFileHandler):
    def __init__(self, filename):
        super().__init__(filename, encoding='utf-8')
        self.setFormatter(logging.Formatter('[%(asctime)s] [%(process)d] %(levelname)s: %(name)s.%(funcName)s(): %(message)s'))

logger = logging.getLogger('duplicate')
logger.addHandler(StderrHandler())

@enum.unique
class HashAlgorism(enum.StrEnum):
    MD5 = 'md5'
    SHA1 = 'sha1'
    SHA256 = 'sha256'

@singleton
class Option(object):
    def __init__(self):
        parser = argparse.ArgumentParser()
        parser.add_argument('-D', '--debug', help='Debug mode.',
            action='store_true')
        parser.add_argument('-s', '--strict', help='Compare file with hash. Default: Compare file with size.',
            action='store_true')
        parser.add_argument('-R', '--recursive', help='Search recursive.',
            action='store_true')
        parser.add_argument('-H', '--hash', help='Hash algorism. (default: "%(default)s")',
            choices=tuple(map(lambda _: _.value, HashAlgorism)), #('md5', 'sha1', 'sha256'),
            default=HashAlgorism.SHA256.value)
        parser.add_argument('-e', '--exclude', help='Matched files exclude.',
            action='append')
        parser.add_argument('path', help='Search path.',
            nargs='+')
        self.parser = parser.parse_args()
        logger.debug(self.parser)

    @property
    def debug(self):
        return self.parser.debug

    @property
    def loglevel(self):
        if self.debug:
            return logging.DEBUG
        return logging.INFO

    @property
    def paths(self):
        return list(map(lambda _: Path(_), self.parser.path))

    @functools.cached_property
    def includes(self):
        #if self.parser.include:
        #    return self.parser.exclude
        return ['*']

    @functools.cached_property
    def excludes(self):
        if self.parser.exclude:
            return self.parser.exclude
        return []

    @functools.cached_property
    def hash(self):
        return HashAlgorism(self.parser.hash)

class Path(object):
    def __init__(self, path):
        if not isinstance(path, pathlib.Path):
            path = pathlib.Path(path)
        self.path = path

    def __repr__(self):
        return str(self)

    def __bytes__(self):
        return bytes(self.path.resolve())

    def __str__(self):
        return str(self.path.resolve())

    @functools.cached_property
    def option(self):
        return Option()

    @functools.cached_property
    def full(self):
        return str(self.path.resolve())

    @functools.cached_property
    def stat(self):
        return self.path.stat()

    @functools.cached_property
    def ctime(self):
        return datetime.datetime.fromtimestamp(self.stat.st_birthtime)

    @functools.cached_property
    def mtime(self):
        return datetime.datetime.fromtimestamp(self.stat.st_mtime)

    @functools.cached_property
    def size(self):
        if self.is_dir():
            return -1
        return self.stat.st_size

    @functools.cached_property
    def hash(self):
        if self.is_dir():
            return ''
        return hashlib.file_digest(self.path.open('rb'), self.option.hash.value).hexdigest()

    def is_dir(self):
        return self.path.is_dir()

    def is_file(self):
        return self.path.is_file()

    def match(self, pattern):
        return self.path.match(pattern)

    def samepath(self, other):
        if not isinstance(other, Path):
            raise TypeError('should be Path')
        return self.path.samefile(other.path)

    @functools.cached_property
    def parent(self):
        return Path(self.path.parent)

    def files(self, exclude_patterns=[]):
        if self.is_file():
            return []
        logger.debug('Start listing for "{!s}"...'.format(self.path))
        return map(lambda _: Path(_),
            filter(lambda _: all(map(lambda pattern: not _.match(pattern), exclude_patterns)),
            filter(lambda _: _.is_file(), self.path.iterdir())))

    def others(self):
        if self.is_dir():
            return []
        logger.debug('Start listing others for "{!s}."'.format(self.path))
        return filter(lambda _: not self.samepath(_), self.parent.files(exclude_patterns=self.option.excludes))

    def samesizes(self):
        if self.is_dir():
            return []
        logger.debug('Search same size for "{!s}."'.format(self.path))
        return filter(lambda _: _.size == self.size, self.others())

    def duplicates(self):
        if self.is_dir():
            return []
        logger.debug('Search duplicate for "{!s}."'.format(self.path))
        return filter(lambda _: _.hash == self.hash, self.samesizes())

def main():
    option = Option()
    logger.setLevel(option.loglevel)
    for path in functools.reduce(lambda _, x: _ + list(x), map(lambda _: _.samesizes(), option.paths[0].files(exclude_patterns=option.excludes)), []):
        print('{}\t"{}"'.format(path.size, path.full))
    return
    files = list(option.paths[0].files())
    for f in files:
        samesizes = list(filter(lambda _: _.size == f.size, filter(lambda _: not f.samepath(_), files)))
        if samesizes:
            print('{} {!s}'.format(f.full, samesizes))

if __name__ == '__main__':
    main()