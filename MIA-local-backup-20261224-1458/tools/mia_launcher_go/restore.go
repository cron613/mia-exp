package main

// 게임 전체(tar+zstd로 묶은 것)를 실행 파일 안에 그대로 넣어 두고(go:embed), 실행할 때
// 옆 폴더에 되살린다. 네트워크 접속은 전혀 없다 — 그래서 어떤 문구도 "다운로드"라고
// 하지 않는다. 묶을 때(tools/mia_launcher_go/cmd/pack) 만든 해시 목록(manifest.json)의
// 전자서명(SLH-DSA-SHAKE-256s)을 먼저 확인하고, 파일 하나하나를 풀면서 그 파일의
// SHA3-512 가 목록과 맞는지 본다 — "청크"(파일) 단위 인증 및 복원.
//
// 진행률·속도·남은 시간은 실제로 처리한 바이트 수와 걸린 시간으로만 계산한다.
// 연출을 위해 일을 더 느리게 만들지 않는다.

import (
	"archive/tar"
	"bytes"
	"crypto/sha3"
	_ "embed"
	"encoding/hex"
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"strings"
	"time"

	"github.com/klauspost/compress/zstd"
	"mia/launcher/manifest"
	"mia/launcher/slhshake"
)

//go:embed game.tar.zst
var gameArchive []byte

//go:embed manifest.json
var manifestBytes []byte

//go:embed manifest.sig
var manifestSig []byte

// 검증용 공개키뿐이다 — 비밀키는 이 실행 파일에도, git 에도 없다(빌드한 사람 컴퓨터에만).
const publicKeyHex = "5b5691a4363401b693bfc7c1f0a3712f093854dceaa95db8a196f42d8adbe05c1bc48810939ac04d8d67c2165bfb3e3898c101bd3cfd6786cb9ee1de63ca7faf"

var (
	ErrBadSignature = errors.New("해시 목록의 서명이 맞지 않습니다 — 설치 묶음이 손상되었거나 변조되었을 수 있습니다")
	errPathEscape   = errors.New("기록 안의 경로가 설치 폴더 밖을 가리킵니다")
)

// Stage 는 지금 실제로 무엇을 하고 있는지 — 화면에 쓰는 문구와 1:1 로 맞춰 둔다.
type Stage int

const (
	StageVerifySignature Stage = iota // 해시 목록 서명 확인
	StageRestoring                    // 기록 복원 + 무결성 검증(파일 단위)
	StageDone
)

// Progress 는 전부 실측값이다 — 꾸며낸 숫자는 하나도 없다.
type Progress struct {
	Stage       Stage
	FilesDone   int
	FilesTotal  int
	BytesDone   int64
	BytesTotal  int64
	BytesPerSec float64 // 최근 구간 처리 속도
	CurrentFile string
}

const chunkSize = 256 * 1024

// restore 는 내장된 game.tar.zst 를 destDir 에 되살린다. onProgress 는 실제 처리량이
// 바뀔 때마다 불린다. 핵심 로직은 restoreArchive 에 있다 — 실제 임베드 데이터를 쓰지
// 않고도(가짜 작은 묶음으로) 서명·무결성 검증 경로를 빠르게 시험할 수 있게 나눴다.
func restore(destDir string, onProgress func(Progress)) error {
	pk, err := hex.DecodeString(publicKeyHex)
	if err != nil {
		return err
	}
	return restoreArchive(gameArchive, manifestBytes, manifestSig, pk, destDir, onProgress)
}

func restoreArchive(archive, manifestJSON, sig, pk []byte, destDir string, onProgress func(Progress)) error {
	report := func(p Progress) {
		if onProgress != nil {
			onProgress(p)
		}
	}

	report(Progress{Stage: StageVerifySignature})
	if !slhshake.Verify(manifestJSON, sig, pk, manifest.Context) {
		return ErrBadSignature
	}
	man, err := manifest.Parse(manifestJSON)
	if err != nil {
		return err
	}

	byPath := make(map[string]manifest.Entry, len(man.Files))
	var totalBytes int64
	for _, e := range man.Files {
		byPath[e.Path] = e
		totalBytes += e.Size
	}

	// The installer streams one archive. A single decoder avoids several
	// compressed/decompressed blocks accumulating on low-memory laptops.
	zr, err := zstd.NewReader(bytes.NewReader(archive), zstd.WithDecoderConcurrency(1), zstd.WithDecoderLowmem(true))
	if err != nil {
		return err
	}
	defer zr.Close()
	tr := tar.NewReader(zr)

	destAbs, err := filepath.Abs(destDir)
	if err != nil {
		return err
	}

	var bytesDone int64
	filesDone := 0
	seen := make(map[string]bool, len(man.Files))

	start := time.Now()
	lastReportAt := start
	var lastReportBytes int64
	const reportInterval = 100 * time.Millisecond

	maybeReport := func(cur string) {
		now := time.Now()
		if now.Sub(lastReportAt) < reportInterval {
			return
		}
		dt := now.Sub(lastReportAt).Seconds()
		speed := 0.0
		if dt > 0 {
			speed = float64(bytesDone-lastReportBytes) / dt
		}
		lastReportAt, lastReportBytes = now, bytesDone
		report(Progress{
			Stage: StageRestoring, FilesDone: filesDone, FilesTotal: len(man.Files),
			BytesDone: bytesDone, BytesTotal: totalBytes, BytesPerSec: speed, CurrentFile: cur,
		})
	}

	buf := make([]byte, chunkSize)
	for {
		hdr, err := tr.Next()
		if err == io.EOF {
			break
		}
		if err != nil {
			return err
		}
		if hdr.Typeflag == tar.TypeDir {
			continue
		}
		entry, ok := byPath[hdr.Name]
		if !ok {
			return fmt.Errorf("해시 목록에 없는 기록: %s", hdr.Name)
		}
		target, err := safeJoin(destAbs, hdr.Name)
		if err != nil {
			return err
		}
		if err := os.MkdirAll(filepath.Dir(target), 0o755); err != nil {
			return err
		}
		mode := os.FileMode(hdr.Mode)
		if mode == 0 {
			mode = 0o644
		}
		f, err := os.OpenFile(target, os.O_WRONLY|os.O_CREATE|os.O_TRUNC, mode.Perm()|0o200)
		if err != nil {
			return err
		}
		h := sha3.New512()
		var written int64
		for written < hdr.Size {
			n, rerr := tr.Read(buf)
			if n > 0 {
				if _, werr := f.Write(buf[:n]); werr != nil {
					f.Close()
					return werr
				}
				h.Write(buf[:n])
				written += int64(n)
				bytesDone += int64(n)
				maybeReport(hdr.Name)
			}
			if rerr == io.EOF {
				break
			}
			if rerr != nil {
				f.Close()
				return rerr
			}
		}
		f.Close()

		got := hex.EncodeToString(h.Sum(nil))
		if got != entry.SHA3 || written != entry.Size {
			return fmt.Errorf("무결성 검증 실패: %s", hdr.Name)
		}
		seen[hdr.Name] = true
		filesDone++
	}

	if len(seen) != len(man.Files) {
		return fmt.Errorf("기록 %d개 중 %d개만 복원됨", len(man.Files), len(seen))
	}

	report(Progress{
		Stage: StageDone, FilesDone: filesDone, FilesTotal: len(man.Files),
		BytesDone: totalBytes, BytesTotal: totalBytes, BytesPerSec: 0,
	})
	return nil
}

// safeJoin 은 base 밖으로 나가는 경로(tar slip)를 막는다.
func safeJoin(base, name string) (string, error) {
	name = strings.ReplaceAll(name, "\\", "/")
	clean := filepath.Join(base, filepath.FromSlash(name))
	if clean != base && !strings.HasPrefix(clean, base+string(os.PathSeparator)) {
		return "", errPathEscape
	}
	return clean, nil
}

