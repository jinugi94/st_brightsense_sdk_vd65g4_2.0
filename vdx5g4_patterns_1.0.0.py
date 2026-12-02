from PyQt5.QtWidgets import (
    QApplication, QWidget, QComboBox, QSpinBox, QLabel,
    QGridLayout, QFormLayout, QHBoxLayout, QVBoxLayout
)
from PyQt5.QtGui import QColor, QPalette
from PyQt5.QtCore import Qt
import sys
import numpy as np


class ColorGridWidget(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("VDx5G4 Patterns")

        # Controls
        self.color_pattern = QComboBox()
        self.color_pattern.addItems(["Mono", "Dual", "RGB"])
        self.exposure = QComboBox()
        self.exposure.addItems(["Single", "Double", "Triple"])
        self.orientation = QComboBox()
        self.orientation.addItems(["Normal", "X Flip", "Y Flip", "XY Flip"])
        self.x_start = QSpinBox()
        self.y_start = QSpinBox()
        self.stat_pattern = QComboBox()
        self.stat_pattern.addItems(["0", "1", "2"])
        self.x_start_acc = QSpinBox()
        self.y_start_acc = QSpinBox()
        self.selected_accumulator = []

        form = QFormLayout()
        form.addRow("Color pattern", self.color_pattern)
        form.addRow("Exposure", self.exposure)
        form.addRow("Orientation", self.orientation)
        form.addRow("X start", self.x_start)
        form.addRow("Y start", self.y_start)
        form.addRow("Statistic pattern", self.stat_pattern)
        form.addRow("X start ACC", self.x_start_acc)
        form.addRow("Y start ACC", self.y_start_acc)

        left_widget = QWidget()
        left_widget.setLayout(form)

        # Grid
        self.grid_labels = [[QLabel() for _ in range(4)] for _ in range(4)]
        grid_layout = QGridLayout()
        for i in range(4):
            for j in range(4):
                label = self.grid_labels[i][j]
                label.setAlignment(Qt.AlignCenter)
                label.setFixedSize(60, 40)
                grid_layout.addWidget(label, i, j)
                # Connect label clicks
                label.mousePressEvent = lambda event, x=i, y=j: self.select_accumulator(x, y)
        right_widget = QWidget()
        right_widget.setLayout(grid_layout)

        # Documentation
        documentation_string = QLabel("Adjust the parameters to see how the grid changes.\n"
                                      "The top left cell is represent the first pixel to output the sensor.\n"
                                      "Click on a cell to select/deselect its accumulator.")
        documentation_string.setAlignment(Qt.AlignCenter)
        self.accumulator_setting_label = QLabel("No accumulator selected")
        self.accumulator_setting_label.setAlignment(Qt.AlignCenter)
        example_label = QLabel("X,Y\nExposure, Acc ID\n")
        example_label.setAlignment(Qt.AlignCenter)
        example_label.setFixedSize(100, 100)
        palette = example_label.palette()
        palette.setColor(QPalette.Window, QColor("lightgray"))
        example_label.setAutoFillBackground(True)
        example_label.setPalette(palette)
        documentation_layout = QVBoxLayout()
        documentation_layout.addWidget(documentation_string)
        documentation_layout.addWidget(self.accumulator_setting_label)
        documentation_layout.addWidget(example_label)

        # Main layout
        main_layout = QHBoxLayout()
        main_layout.addWidget(left_widget)
        main_layout.addWidget(right_widget)
        main_layout.addLayout(documentation_layout)
        self.setLayout(main_layout)

        # Connect signals
        self.color_pattern.currentIndexChanged.connect(self.update_grid)
        self.exposure.currentIndexChanged.connect(self.update_grid)
        self.orientation.currentIndexChanged.connect(self.update_grid)
        self.stat_pattern.currentIndexChanged.connect(self.update_grid)
        self.x_start.valueChanged.connect(self.update_grid)
        self.y_start.valueChanged.connect(self.update_grid)
        self.x_start_acc.valueChanged.connect(self.update_grid)
        self.y_start_acc.valueChanged.connect(self.update_grid)

        self.update_grid()

    def select_accumulator(self, x, y):
        label = self.grid_labels[x][y]
        accumulator_id = label.text().split(',')[-1]
        i = int(accumulator_id)
        if i in self.selected_accumulator:
            self.selected_accumulator.remove(i)
        else:
            self.selected_accumulator.append(i)
            if len(self.selected_accumulator) > 3:
                self.selected_accumulator.pop(0)
        self.update_grid()
        print("Selected accumulators:", self.selected_accumulator)

    def update_grid(self):
        color_mode = self.color_pattern.currentText()
        exposure_mode = self.exposure.currentText()
        orientation = self.orientation.currentText()
        statistique_pattern = self.stat_pattern.currentText()
        x_start = self.x_start.value()
        y_start = self.y_start.value()
        x_start_acc = self.x_start_acc.value()
        y_start_acc = self.y_start_acc.value()

        # getting color pattern
        colors = {
            "Mono": [[QColor("lightGray"), QColor("lightGray")], [QColor("lightGray"), QColor("lightGray")]],
            "Dual": [[QColor("purple"), QColor("lightGray")], [QColor("purple"), QColor("purple")]],
            "RGB": [[QColor("red"), QColor("green")], [QColor("green"), QColor("blue")]]
        }
        color_list = colors[color_mode]

        # Getting exposure pattern
        exposures = {
            "Single": [['A', 'A'], ['A', 'A'], ['A', 'A'], ['A', 'A'], ],
            "Double": [['A', 'B'], ['A', 'A'], ['A', 'B'], ['A', 'A'], ],
            "Triple": [['A', 'B'], ['A', 'A'], ['C', 'B'], ['C', 'C'], ],
        }
        exposure_list = exposures[exposure_mode]

        if "X" in orientation:
            color_list = np.fliplr(color_list)
            exposure_list = np.fliplr(exposure_list)
        if "Y" in orientation:
            color_list = np.flipud(color_list)
            exposure_list = np.flipud(exposure_list)

        # Getting statistic pattern
        patterns = {
            '0': [0, 1, 2],
            '1': [[0, 1], [2, 3]],
            '2': [[0, 1, 2, 3], [4, 5, 6, 7], [8, 9, 10, 11], [12, 13, 14, 15]],
        }
        pattern_list = patterns[statistique_pattern]

        for i in range(4):
            for j in range(4):
                # Orientation logic
                x = i + x_start
                y = j + y_start

                # Color selection
                color = color_list[y % 2][x % 2]
                exposure = exposure_list[y % 4][x % 2]
                if statistique_pattern == '0':
                  accumulator_id = pattern_list[(i - x_start_acc + 2) % 3]
                elif statistique_pattern == '1':
                  accumulator_id = pattern_list[(j - y_start_acc + 2) % 2][(i + x_start_acc + 2) % 2]
                elif statistique_pattern == '2':
                  accumulator_id = pattern_list[(j - y_start_acc + 2) % 4][(i + x_start_acc + 2) % 4]
                else:
                    raise ValueError("Invalid statistic pattern")
                label = self.grid_labels[j][i]
                # Change label transparency for exposure A
                if len(self.selected_accumulator) == 0:
                    color.setAlpha(255)
                elif accumulator_id in self.selected_accumulator:
                    color.setAlpha(255)
                else:
                    color.setAlpha(64)
                palette = label.palette()
                palette.setColor(QPalette.Window, color)
                # Adjust text color for visibility
                if color in [QColor("lightGray"), QColor("red")]:
                    palette.setColor(QPalette.WindowText, QColor("black"))
                else:
                    palette.setColor(QPalette.WindowText, QColor("white"))
                # Change lines based on exposure
                if exposure_mode == 'Single':
                    label.setStyleSheet("border: 4px solid lightGray;")
                elif exposure == 'A':
                    label.setStyleSheet("border: 4px solid darkRed;")
                elif exposure == 'B':
                    label.setStyleSheet("border: 4px solid darkGray;")
                else:  # exposure 'C'
                    label.setStyleSheet("border: 4px solid Yellow;")
                label.setAutoFillBackground(True)
                label.setPalette(palette)
                label.setText(f"{x},{y}\n{exposure},{accumulator_id}")


        accumulator_description = ''
        channel_stat_ctrl_pat_sel = int(statistique_pattern) << 0
        channel_stat_ctrl_ch_ctrl_enable = 1 << 29
        channel_stat_ctrl_roi_ctrl_enable = 1 << 30

        channel_stat_ctrl = channel_stat_ctrl_pat_sel + channel_stat_ctrl_ch_ctrl_enable + channel_stat_ctrl_roi_ctrl_enable

        if len(self.selected_accumulator)==0:
            accumulator_description += 'No accumulator selected\n'
        if len(self.selected_accumulator)>0:
            channel_stat_ctrl += 1 << 12  # CHO_EN
            channel_stat_ctrl += self.selected_accumulator[0] << 8  # CHO_SEL
            accumulator_description += f'ACC0 : {self.selected_accumulator[0]}\n'
        if len(self.selected_accumulator)>1:
            channel_stat_ctrl += 1 << 20  # CH1_EN
            channel_stat_ctrl += self.selected_accumulator[1] << 16  # CH1_SEL
            accumulator_description += f'ACC1 : {self.selected_accumulator[1]}\n'
        if len(self.selected_accumulator)>2:
            channel_stat_ctrl += 1 << 28  # CH2_EN
            channel_stat_ctrl += self.selected_accumulator[2] << 24  # CH2_SEL
            accumulator_description += f'ACC2 : {self.selected_accumulator[2]}\n'
        accumulator_description += '\nCHANNEL_STAT_CTRL {0x4a4} = ' + f'0x{channel_stat_ctrl:08X}'

        self.accumulator_setting_label.setText(accumulator_description)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    win = ColorGridWidget()
    win.show()
    sys.exit(app.exec_())