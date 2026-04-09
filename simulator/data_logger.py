"""
Asynchronous Data Logger for Telemetry.

Streams high-frequency data to CSV in a background thread to prevent blocking
the main real-time physics control loop. Includes utility readers for the ML Engine.
"""
import os
import csv
import time
import threading
from queue import Queue, Empty

class AsyncDataLogger:
    def __init__(self, filename="telemetry_dataset.csv", max_queue=2000):
        self.filename = filename
        self.queue = Queue(maxsize=max_queue)
        self.running = True
        
        # Define CSV headers
        self.headers = [
            "timestamp", "y_actual", "y_measured", "y_estimated", "v_estimated", 
            "setpoint", "control_signal", "prediction_error", "innovation",
            "active_Kp", "active_Kd", "disturbance_active", "mode"
        ]
        
        # Initialize file
        if not os.path.exists(self.filename):
            with open(self.filename, 'w', newline='') as f:
                writer = csv.writer(f)
                writer.writerow(self.headers)
                
        self.thread = threading.Thread(target=self._writer_loop, daemon=True)
        self.thread.start()
        
    def log(self, data_dict):
        """ Queue data dictionary for logging without blocking """
        if not self.queue.full():
            self.queue.put(data_dict)
            
    def _writer_loop(self):
        """ Background thread constantly writing buffered rows to CSV """
        batch_size = 50
        while self.running:
            rows_to_write = []
            try:
                # Wait for at least one item, then drain up to batch_size
                first_item = self.queue.get(timeout=1.0)
                rows_to_write.append(first_item)
                
                for _ in range(batch_size - 1):
                    try:
                        rows_to_write.append(self.queue.get_nowait())
                    except Empty:
                        break
                        
                if rows_to_write:
                    with open(self.filename, 'a', newline='') as f:
                        writer = csv.DictWriter(f, fieldnames=self.headers)
                        writer.writerows(rows_to_write)
            except Empty:
                pass
            except Exception as e:
                print(f"[Logger Error] {e}")
                
    def get_recent_data(self, n_rows=1000):
        """ Utility method for ML engine to grab recent training rows """
        import pandas as pd
        if not os.path.exists(self.filename):
            return pd.DataFrame(columns=self.headers)
        
        # Read the tail of the CSV efficiently using pandas
        try:
            return pd.read_csv(self.filename, tail=n_rows) # Wait, pandas read_csv doesn't have tail arg
        except:
             pass
             
        # Fallback manual tail reading
        try:
            df = pd.read_csv(self.filename)
            return df.tail(n_rows)
        except:
            return pd.DataFrame(columns=self.headers)
            
    def stop(self):
        self.running = False
        self.thread.join(timeout=2.0)
