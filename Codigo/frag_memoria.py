import threading
import time
import random
import json
from dataclasses import dataclass
from typing import List, Optional
from enum import Enum

class BlockStatus(Enum):
    FREE = "LIVRE"
    OCCUPIED = "OCUPADO"

@dataclass
class MemoryBlock:
    id: int
    start: int
    size: int
    status: BlockStatus
    process_id: Optional[int] = None
    requested_size: Optional[int] = None

class MemoryManager:
    def __init__(self, total_size: int, strategy: str = "first_fit", enable_coalescing: bool = True):
        self.total_size = total_size
        self.strategy = strategy
        self.enable_coalescing = enable_coalescing
        self.blocks = [MemoryBlock(0, 0, total_size, BlockStatus.FREE)]
        self.lock = threading.Lock()
        self.next_block_id = 1
        
    def allocate(self, process_id: int, size: int) -> Optional[int]:
        with self.lock:
            strategies = {"first_fit": self._first_fit, "best_fit": self._best_fit, "worst_fit": self._worst_fit}
            block_idx = strategies.get(self.strategy, self._first_fit)(size)
            
            if block_idx is None:
                print(f"❌ [P{process_id}] FALHA ao alocar {size}KB")
                return None
            
            block = self.blocks[block_idx]
            allocated_id = block.id
            
            if block.size > size:
                self.blocks.insert(block_idx + 1, MemoryBlock(self.next_block_id, block.start + size, block.size - size, BlockStatus.FREE))
                self.next_block_id += 1
                block.size = size
            
            block.status, block.process_id, block.requested_size = BlockStatus.OCCUPIED, process_id, size
            frag = f" (Frag.Interna: {block.size - size}KB)" if block.size > size else ""
            print(f" [P{process_id}] Alocou {size}KB → Bloco {allocated_id}{frag}")
            return allocated_id
    
    def deallocate(self, process_id: int, block_id: int) -> bool:
        with self.lock:
            for i, block in enumerate(self.blocks):
                if block.id == block_id and block.status == BlockStatus.OCCUPIED and block.process_id == process_id:
                    print(f" [P{process_id}] Liberou {block.size}KB ← Bloco {block_id}")
                    block.status, block.process_id, block.requested_size = BlockStatus.FREE, None, None
                    if self.enable_coalescing:
                        self._coalesce(i)
                    return True
        return False
    
    def _first_fit(self, size: int) -> Optional[int]:
        return next((i for i, b in enumerate(self.blocks) if b.status == BlockStatus.FREE and b.size >= size), None)
    
    def _best_fit(self, size: int) -> Optional[int]:
        candidates = [(i, b.size) for i, b in enumerate(self.blocks) if b.status == BlockStatus.FREE and b.size >= size]
        return min(candidates, key=lambda x: x[1])[0] if candidates else None
    
    def _worst_fit(self, size: int) -> Optional[int]:
        candidates = [(i, b.size) for i, b in enumerate(self.blocks) if b.status == BlockStatus.FREE and b.size >= size]
        return max(candidates, key=lambda x: x[1])[0] if candidates else None
    
    def _coalesce(self, idx: int):
        merged = False
        while idx < len(self.blocks) - 1 and self.blocks[idx].status == BlockStatus.FREE and self.blocks[idx + 1].status == BlockStatus.FREE:
            self.blocks[idx].size += self.blocks[idx + 1].size
            self.blocks.pop(idx + 1)
            merged = True
        while idx > 0 and self.blocks[idx - 1].status == BlockStatus.FREE and self.blocks[idx].status == BlockStatus.FREE:
            self.blocks[idx - 1].size += self.blocks[idx].size
            self.blocks.pop(idx)
            idx -= 1
            merged = True
        if merged:
            print(" Coalescing: Blocos unidos")
    
    def display_memory_map(self):
        with self.lock:
            print("\n" + "="*80)
            print(f"{'ID':<6} {'Posição':<18} {'Tam':<8} {'Status':<10} {'Proc':<8} {'Desperdício'}")
            print("-"*80)
            for b in self.blocks:
                waste = f"{b.size - b.requested_size}KB" if b.status == BlockStatus.OCCUPIED and b.requested_size and b.size > b.requested_size else "-"
                print(f"{b.id:<6} {b.start}-{b.start + b.size:<13} {b.size:<8} {b.status.value:<10} {f'P{b.process_id}' if b.process_id else '-':<8} {waste}")
            print("="*80)
    
    def display_statistics(self):
        with self.lock:
            free_blocks = [b.size for b in self.blocks if b.status == BlockStatus.FREE]
            total_free = sum(free_blocks)
            internal_frag = sum(b.size - b.requested_size for b in self.blocks if b.status == BlockStatus.OCCUPIED and b.requested_size)
            external_frag = total_free - max(free_blocks, default=0) if len(free_blocks) > 1 else 0
            
            print("\n" + "="*80)
            print("ESTATÍSTICAS E FRAGMENTAÇÃO")
            print("="*80)
            print(f"Memória Total: {self.total_size}KB | Estratégia: {self.strategy.upper()} | Coalescing: {'ATIVADO' if self.enable_coalescing else 'DESATIVADO'}")
            print(f"Ocupada: {self.total_size - total_free}KB | Livre: {total_free}KB | Blocos: {len(self.blocks)}")
            print(f"\n Fragmentação INTERNA:  {internal_frag}KB (desperdício dentro dos blocos)")
            print(f" Fragmentação EXTERNA:  {external_frag}KB (espaço livre não utilizável)")
            print(f" Maior Bloco Livre:     {max(free_blocks, default=0)}KB")
            if external_frag > 0:
                print(f"\n {total_free}KB livres, espalhados em {len(free_blocks)} blocos!")
            print("="*80 + "\n")

def process_simulation(manager: MemoryManager, config: dict):
    pid, allocated = config['id'], []
    
    if 'sequence' in config and config['sequence']:
        for op in config['sequence']:
            if op['action'] == 'allocate':
                bid = manager.allocate(pid, op['size'])
                if bid is not None:
                    allocated.append(bid)
            elif op['action'] == 'deallocate' and allocated:
                idx = min(op.get('block_index', 0), len(allocated) - 1)
                if manager.deallocate(pid, allocated[idx]):
                    allocated.remove(allocated[idx])
            time.sleep(config.get('delay', 0.3))
    else:
        for _ in range(config['operations']):
            if random.choice(['allocate', 'deallocate']) == 'allocate' or not allocated:
                bid = manager.allocate(pid, random.randint(config.get('min_allocation_size', 10), config.get('max_allocation_size', 100)))
                if bid is not None:
                    allocated.append(bid)
            else:
                bid = random.choice(allocated)
                if manager.deallocate(pid, bid):
                    allocated.remove(bid)
            time.sleep(config.get('delay', 0.3))
    
    for bid in allocated[:]:
        manager.deallocate(pid, bid)
        time.sleep(0.1)
    print(f" [P{pid}] Finalizado")

def load_config(filename: str = 'config.json') -> Optional[dict]:
    try:
        with open(filename, 'r', encoding='utf-8') as f:
            return json.load(f)
    except FileNotFoundError:
        example = {"memory_size": 500, "allocation_strategy": "first_fit", "enable_coalescing": False,
                   "processes": [{"id": 1, "operations": 6, "delay": 0.3, "sequence": [{"action": "allocate", "size": 80}, {"action": "allocate", "size": 80}, 
                   {"action": "allocate", "size": 80}, {"action": "deallocate", "block_index": 1}, {"action": "allocate", "size": 40}]},
                   {"id": 2, "operations": 5, "min_allocation_size": 20, "max_allocation_size": 50, "delay": 0.35, "sequence": []}]}
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(example, f, indent=2)
        print(f"Arquivo '{filename}' criado. Execute novamente.")
        return None

def main():
    print("="*80 + "\nSIMULADOR DE FRAGMENTAÇÃO DE MEMÓRIA\n" + "="*80)
    config = load_config('config.json')
    if not config:
        return
    
    manager = MemoryManager(config.get('memory_size', 1000), config.get('allocation_strategy', 'first_fit'), config.get('enable_coalescing', True))
    print(f"\nMemória: {manager.total_size}KB | Estratégia: {manager.strategy.upper()} | Coalescing: {'ATIVADO' if manager.enable_coalescing else 'DESATIVADO'}\n")
    input("ENTER para iniciar")
    
    print("\n" + "="*80 + "\nINICIANDO SIMULAÇÃO\n" + "="*80 + "\n")
    threads = [threading.Thread(target=process_simulation, args=(manager, p)) for p in config.get('processes', [])]
    for t in threads:
        t.start()
        time.sleep(0.8)
    for t in threads:
        t.join()
    
    print("\n" + "="*80 + "\nSIMULAÇÃO CONCLUÍDA\n" + "="*80)
    manager.display_memory_map()
    manager.display_statistics()

if __name__ == "__main__":
    main()